from src.agents.chatbot_qa_agent import ChatbotQAAgent
from src.agents.domain_parallel_agent import DomainParallelAgent
from src.agents.intent_routing_agent import IntentRoutingAgent
from src.agents.response_composer_agent import ResponseComposerAgent


def test_chatbot_qa_reuses_injected_agent_instances():
    intent_routing_agent = IntentRoutingAgent(enable_exact_caching=False, enable_tracing=False)
    domain_parallel_agent = DomainParallelAgent(enable_exact_caching=False, enable_tracing=False)
    response_composer_agent = ResponseComposerAgent(enable_exact_caching=False, enable_tracing=False)

    chatbot_qa_agent = ChatbotQAAgent(
        intent_routing_agent=intent_routing_agent,
        domain_parallel_agent=domain_parallel_agent,
        response_composer_agent=response_composer_agent,
        enable_exact_caching=False,
        enable_tracing=False,
    )

    assert chatbot_qa_agent._intent_routing_agent is intent_routing_agent
    assert chatbot_qa_agent._domain_parallel_agent is domain_parallel_agent
    assert chatbot_qa_agent._response_composer_agent is response_composer_agent
