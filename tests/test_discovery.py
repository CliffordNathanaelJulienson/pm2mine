from pm2mine.discovery import discover
from tests.helpers import log_from_traces

HAPPY = ["Bike dropped off", "Estimate given", "Repair done", "Customer picked up"]
WITH_PARTS = ["Bike dropped off", "Estimate given", "Parts ordered", "Repair done",
              "Customer picked up"]

# Six cases: four take the happy path, two order parts. Planted on purpose.
TRACES = {
    "T-1": HAPPY, "T-2": HAPPY, "T-3": HAPPY, "T-4": HAPPY,
    "T-5": WITH_PARTS, "T-6": WITH_PARTS,
}


def test_cases_walking_the_same_path_form_one_variant():
    discovery = discover(log_from_traces(TRACES))

    assert len(discovery.variants) == 2
    assert discovery.variants[0].sequence == tuple(HAPPY)
    assert discovery.variants[0].case_count == 4
    assert discovery.variants[0].share == 4 / 6


def test_variants_are_ordered_by_how_common_they_are():
    discovery = discover(log_from_traces(TRACES))

    counts = [variant.case_count for variant in discovery.variants]
    assert counts == sorted(counts, reverse=True)


def test_the_common_variants_covering_most_cases_can_be_taken():
    discovery = discover(log_from_traces(TRACES))

    assert len(discovery.covering(0.5)) == 1
    assert len(discovery.covering(0.9)) == 2


def test_directly_follows_edges_are_counted_by_case():
    discovery = discover(log_from_traces(TRACES))

    assert discovery.edge_cases[("Bike dropped off", "Estimate given")] == 6
    assert discovery.edge_cases[("Estimate given", "Parts ordered")] == 2
    assert discovery.edge_cases[("Estimate given", "Repair done")] == 4
    assert ("Parts ordered", "Customer picked up") not in discovery.edge_cases


def test_start_and_end_activities_are_reported():
    discovery = discover(log_from_traces(TRACES))

    assert discovery.start_activities == {"Bike dropped off": 6}
    assert discovery.end_activities == {"Customer picked up": 6}


def test_activity_counts_separate_events_from_cases():
    traces = {"T-1": ["Bike dropped off", "Parts ordered", "Parts ordered",
                      "Customer picked up"]}
    discovery = discover(log_from_traces(traces))

    assert discovery.activity_events["Parts ordered"] == 2
    assert discovery.activity_cases["Parts ordered"] == 1


def test_a_single_step_case_has_no_edges():
    discovery = discover(log_from_traces({"T-1": ["Bike dropped off"]}))

    assert discovery.edge_cases == {}
    assert discovery.start_activities == {"Bike dropped off": 1}
    assert discovery.end_activities == {"Bike dropped off": 1}


def test_an_empty_log_discovers_nothing_without_failing():
    discovery = discover(log_from_traces({}))

    assert discovery.variants == ()
    assert discovery.edge_cases == {}
