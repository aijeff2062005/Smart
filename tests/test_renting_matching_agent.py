from src.agents.renting_matching_agent.renting_matching_query import RentingMatchingAgent


def test_renting_matching_skipped_query_plan_matches_buyer_empty_filters():
    agent = RentingMatchingAgent(enable_exact_caching=False, enable_tracing=False)

    plan = agent._build_skipped_query_plan()

    assert plan.filters.listing_type is None
