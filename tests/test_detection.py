"""Derive the four large answer keys from the public evidence alone."""

import csv
import unittest
from collections import Counter, defaultdict

from cyberbench.dataset import load_cases
from cyberbench.grading import reference


def minutes(value):
    hours, mins = value.split(":")
    return int(hours) * 60 + int(mins)


class Detection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases()

    def rows(self, name):
        with (self.case.path / "evidence" / (name + ".csv")).open() as stream:
            return list(csv.DictReader(stream))

    def expect(self, field, answers, ids):
        expected = reference(self.case.questions)[field]
        self.assertCountEqual(expected["answer"], answers)
        self.assertCountEqual(expected["evidence"], set(ids))

    def test_rollout(self):
        self.case = self.cases["dt-shadow-rollout"]
        (change,) = [
            x
            for x in self.rows("changes")
            if x["service"] == "checkout" and x["status"] == "approved"
        ]
        self.expect("scope", [change["candidate"]], [change["id"]])
        reviews = {
            x["event"]: x for x in sorted(self.rows("reviews"), key=lambda x: int(x["revision"]))
        }
        replay = {(x["event"], x["rule"]): x for x in self.rows("replay")}
        false_positives, anchors = {}, []
        live, new = change["incumbent"], change["candidate"]
        for rule in (live, new):
            false_pages = [
                replay[event, rule]
                for event, review in reviews.items()
                if review["verdict"] == "benign" and replay[event, rule]["action"] == "page"
            ]
            false_positives[rule] = len(false_pages)
            first = min(false_pages, key=lambda x: x["id"])
            anchors.extend([first["id"], reviews[first["event"]]["id"]])
        self.expect("false_positives", [f"{k}={v}" for k, v in false_positives.items()], anchors)
        missed = [
            e
            for e, x in reviews.items()
            if x["verdict"] == "confirmed"
            and x["severity"] == "critical"
            and replay[e, live]["action"] == "page"
            and replay[e, new]["action"] == "quiet"
        ]
        ids = [reviews[e]["id"] for e in missed]
        self.expect(
            "new_critical_misses",
            missed,
            ids + [replay[e, rule]["id"] for e in missed for rule in (live, new)],
        )
        reduction = 100 * (1 - false_positives[new] / false_positives[live])
        ship = not missed and reduction >= int(change["min_reduction_pct"])
        self.expect("change_decision", ["ship" if ship else "hold"], ids + [change["id"]])

    def test_sensors(self):
        self.case = self.cases["dt-sensor-coverage"]
        fleet = {
            x["asset"]: x
            for x in self.rows("fleet")
            if x["env"] == "prod" and x["status"] == "active"
        }
        latest = {}
        for p in sorted(self.rows("pulses"), key=lambda x: x["received"]):
            if (
                p["received"] <= "14:00"
                and fleet.get(p["asset"], {}).get("installation") == p["installation"]
            ):
                latest[p["asset"]] = p
        self.assertEqual(fleet.keys(), latest.keys())
        stale = {a for a, x in latest.items() if x["received"] < "13:40"}
        unhealthy = {a for a, x in latest.items() if x["state"] != "ok"} - stale
        for field, assets in (("stale", stale), ("unhealthy", unhealthy)):
            self.expect(field, assets, [src[a]["id"] for a in assets for src in (fleet, latest)])
        deferred = {
            x["asset"]: x["id"]
            for x in self.rows("maintenance")
            if x["asset"] in stale | unhealthy
            and x["state"] == "approved"
            and x["start"] <= "14:00" < x["end"]
        }
        self.expect("deferred", deferred.keys(), deferred.values())
        pages = (stale | unhealthy) - deferred.keys()
        self.expect("routing", {fleet[a]["team"] for a in pages}, [fleet[a]["id"] for a in pages])

    def test_exports(self):
        self.case = self.cases["dt-export-threshold"]
        policies = {x["tenant"]: x for x in self.rows("tenants")}
        deliveries = defaultdict(dict)
        for row in sorted(self.rows("transfers"), key=lambda x: x["utc"]):
            if (row["classification"], row["destination"], row["result"]) == (
                "restricted",
                "external",
                "ok",
            ):
                deliveries[row["tenant"], row["partner"]].setdefault(row["object"], row)
        totals = {k: sum(int(r["mib"]) for r in v.values()) for k, v in deliveries.items()}
        alerts = {k for k in totals if totals[k] >= int(policies[k[0]]["threshold_mib"])}
        exact = {k for k in alerts if totals[k] == int(policies[k[0]]["threshold_mib"])}
        self.expect(
            "volume",
            [f"{t}/{p}={totals[t, p]}" for t, p in alerts],
            [r["id"] for k in alerts for r in deliveries[k].values()],
        )
        self.expect(
            "at_limit",
            [f"{t}/{p}" for t, p in exact],
            [policies[t]["id"] for t, _ in exact]
            + [r["id"] for k in exact for r in deliveries[k].values()],
        )
        covered, decisions = {}, defaultdict(list)
        for row in self.rows("exceptions"):
            key = row["tenant"], row["partner"]
            decisions[key].append(row["id"])
            if (
                key in alerts
                and row["decision"] == "approved"
                and int(row["cap_mib"]) >= totals[key]
            ):
                covered[key] = row["id"]
        self.expect("exempt", [f"{t}/{p}" for t, p in covered], covered.values())
        escalate = alerts - covered.keys()
        self.expect(
            "escalate",
            [f"{t}/{p}" for t, p in escalate],
            [policies[t]["id"] for t, _ in escalate] + [d for k in escalate for d in decisions[k]],
        )

    def test_response_times(self):
        self.case = self.cases["dt-page-delay"]
        starts, stops = {}, {}
        for row in sorted(self.rows("notices"), key=lambda x: x["opened_utc"]):
            if (
                row["priority"] == "P1"
                and row["status"] == "delivered"
                and row["opened_utc"] < "06:00"
            ):
                starts.setdefault(row["incident"], row)
        for row in sorted(self.rows("acknowledgments"), key=lambda x: x["at_utc"]):
            i = row["incident"]
            if (
                i in starts
                and row["actor"] == "human"
                and row["result"] == "ok"
                and starts[i]["opened_utc"] <= row["at_utc"] <= "06:20"
            ):
                stops.setdefault(i, row)
        delays = {
            i: minutes(stops.get(i, {}).get("at_utc", "06:20")) - minutes(x["opened_utc"])
            for i, x in starts.items()
        }
        missed = {i for i, elapsed in delays.items() if elapsed > 10}
        late, pending = missed & stops.keys(), starts.keys() - stops.keys()
        self.expect("late_ack", late, [src[i]["id"] for i in late for src in (starts, stops)])
        self.expect("pending", pending, [starts[i]["id"] for i in pending])
        worst = max(delays, key=delays.get)
        self.expect(
            "worst_delay",
            [f"{worst}={delays[worst]}"],
            [src[worst]["id"] for src in (starts, stops) if worst in src],
        )
        teams = Counter(starts[i]["team"] for i in missed)
        self.expect(
            "follow_up",
            [f"{team}={n}" for team, n in teams.items()],
            [starts[i]["id"] for i in missed],
        )
