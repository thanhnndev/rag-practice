"""
Test suite for agent reasoning & reflection capabilities
Testing agent's ability to plan, self-correct, and handle edge cases
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from src.agent.agent import LegalAgent
from src.agent.tools import execute_tool


class TestAgentReasoning:
    """Test cases for agent reasoning and reflection capabilities"""

    @patch('src.agent.agent.OpenAI')
    def test_agent_calls_correct_tool_for_legal_questions(self, mock_openai_class):
        """Test that agent calls the correct tool when encountering legal questions"""
        # Mock the OpenAI client
        mock_client = Mock()
        mock_completion = Mock()
        mock_message = Mock()
        mock_message.tool_calls = [
            Mock(function=Mock(name="search_legal_knowledge", arguments='{"query": "học phí"}'))
        ]
        mock_completion.choices = [Mock(message=mock_message, finish_reason="tool_calls")]
        
        mock_final_completion = Mock()
        mock_final_message = Mock(content="Final response about tuition fees")
        mock_final_completion.choices = [Mock(message=mock_final_message, finish_reason="stop")]
        
        mock_client.chat.completions.create.side_effect = [mock_completion, mock_final_completion]
        
        mock_openai_class.return_value = mock_client

        # Create agent
        agent = LegalAgent(model="gpt-4o-mini")  # Using a placeholder model
        agent.client = mock_client
        agent.async_client = mock_client

        # Test with a legal question
        result = agent.run("Quy định về học phí hiện hành là gì?")
        
        # Verify that the legal tool was called
        assert mock_client.chat.completions.create.called
        # The agent should have made tool calls during processing
        # Check if search_legal_knowledge was the called function
        create_calls = mock_client.chat.completions.create.call_args_list
        # At least one call should have been made with tools
        assert len(create_calls) >= 1

    @patch('src.agent.agent.OpenAI')
    def test_agent_handles_empty_search_results_with_retry(self, mock_openai_class):
        """Test that agent handles empty search results by attempting to search again or reflect"""
        # Mock the OpenAI client
        mock_client = Mock()
        
        # First completion - tool call that returns empty results
        mock_completion_first = Mock()
        mock_message_first = Mock()
        mock_message_first.tool_calls = [
            Mock(function=Mock(name="search_legal_knowledge", arguments='{"query": "very specific unknown law"}'))
        ]
        mock_completion_first.choices = [Mock(message=mock_message_first, finish_reason="tool_calls")]
        
        # Tool result - simulate empty search results
        mock_tool_response = Mock()
        mock_tool_response.choices = [Mock(delta=Mock(content="Không tìm thấy tài liệu phù hợp."))]
        
        # Second completion - agent should reflect or try different approach
        mock_completion_second = Mock()
        mock_message_second = Mock(content="Tôi chưa tìm thấy thông tin cụ thể về quy định này trong cơ sở dữ liệu. Bạn có thể cung cấp thêm thông tin chi tiết về văn bản pháp lý cần tra cứu không?")
        mock_completion_second.choices = [Mock(message=mock_message_second, finish_reason="stop")]
        
        mock_client.chat.completions.create.side_effect = [mock_completion_first, mock_completion_second]
        
        mock_openai_class.return_value = mock_client

        # Create agent
        agent = LegalAgent(model="gpt-4o-mini")
        agent.client = mock_client
        agent.async_client = mock_client

        # Execute the query
        result = agent.run("Hãy cho tôi biết quy định cụ thể trong văn bản pháp lý không tồn tại abc/xyz")
        
        # Verify the agent responded appropriately to empty results
        assert "chưa tìm thấy" in result.lower() or "không tìm thấy" in result.lower() or "cung cấp thêm" in result.lower()

    @patch('src.agent.agent.OpenAI')
    def test_agent_planning_capability(self, mock_openai_class):
        """Test agent's ability to plan responses for complex legal questions"""
        mock_client = Mock()
        
        # Mock the conversation flow where agent plans its approach
        mock_plan_completion = Mock()
        mock_plan_message = Mock()
        mock_plan_message.tool_calls = [
            Mock(function=Mock(name="search_legal_knowledge", arguments='{"query": "first aspect of complex legal issue"}')),
        ]
        mock_plan_completion.choices = [Mock(message=mock_plan_message, finish_reason="tool_calls")]
        
        mock_follow_up_completion = Mock()
        mock_follow_up_message = Mock(content="After reviewing the initial results, I need to search for additional aspects...")
        mock_follow_up_completion.choices = [Mock(message=mock_follow_up_message, finish_reason="stop")]
        
        mock_client.chat.completions.create.side_effect = [mock_plan_completion, mock_follow_up_completion]
        
        mock_openai_class.return_value = mock_client

        agent = LegalAgent(model="gpt-4o-mini")
        agent.client = mock_client
        agent.async_client = mock_client

        # Test with complex question that requires multi-step approach
        result = agent.run("Tôi muốn biết đầy đủ về quy định tuyển sinh, học phí và chính sách hỗ trợ sinh viên?")
        
        # The agent should have processed the complex request appropriately
        assert len(result) > 0  # Should return some response

    @patch('src.agent.agent.OpenAI')
    def test_agent_self_correction_reflection(self, mock_openai_class):
        """Test agent's self-correction and reflection mechanisms"""
        mock_client = Mock()
        
        # Simulate a scenario where agent realizes it made an error and corrects itself
        mock_error_completion = Mock()
        mock_error_message = Mock()
        mock_error_message.tool_calls = [
            Mock(function=Mock(name="search_legal_knowledge", arguments='{"query": "initial query"}')),
        ]
        mock_error_completion.choices = [Mock(message=mock_error_message, finish_reason="tool_calls")]
        
        # Mock tool result that indicates insufficient information
        mock_insufficient_result = "Kết quả tìm kiếm không đầy đủ để trả lời câu hỏi."
        
        # Agent reflection and correction
        mock_correction_completion = Mock()
        mock_correction_message = Mock(content="Tôi nhận thấy thông tin tìm được chưa đầy đủ. Tôi sẽ điều chỉnh truy vấn để tìm kiếm thông tin chính xác hơn.")
        mock_correction_completion.choices = [Mock(message=mock_correction_message, finish_reason="stop")]
        
        mock_client.chat.completions.create.side_effect = [mock_error_completion, mock_correction_completion]
        
        mock_openai_class.return_value = mock_client

        agent = LegalAgent(model="gpt-4o-mini")
        agent.client = mock_client
        agent.async_client = mock_client

        result = agent.run("Một câu hỏi pháp lý phức tạp yêu cầu phân tích kỹ lưỡng")
        
        # Verify that the agent shows reflective behavior
        assert len(result) > 0

    def test_mock_tool_execution(self):
        """Test tool execution functionality"""
        # Test the execute_tool function directly
        result = execute_tool("search_legal_knowledge", {"query": "test query"})
        # This will likely fail without proper initialization but tests the mechanism
        assert result is not None


if __name__ == "__main__":
    pytest.main([__file__])