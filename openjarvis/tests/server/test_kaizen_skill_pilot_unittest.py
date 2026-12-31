"""Piloto opt-in, exercitado sem modelo ou contas reais."""
import os
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from openjarvis.core.types import Message, Role
from openjarvis.server.kaizen_skill_pilot import select_skill
from openjarvis.server.routes import _ensure_identity_prompt, _handle_agent, _handle_direct, _handle_stream
from openjarvis.server.models import ChatCompletionRequest, ChatMessage
from openjarvis.agents._stubs import AgentResult


class SkillPilotTests(unittest.TestCase):
    def messages(self, content="Ajude com minha revisão semanal"):
        return [Message(role=Role.USER, content=content)]

    def test_opt_in_and_matching(self):
        with patch.dict(os.environ, {"KAIZEN_LOCAL_PROFILE": "1", "KAIZEN_HABILIDADES_PILOTO": "0"}):
            self.assertEqual(select_skill(self.messages()), "")
        with patch.dict(os.environ, {"KAIZEN_LOCAL_PROFILE": "1", "KAIZEN_HABILIDADES_PILOTO": "1"}):
            self.assertIn("Não invente", select_skill(self.messages()))
            self.assertEqual(select_skill(self.messages("Qual é a capital do Brasil?")), "")
        with patch.dict(os.environ, {"KAIZEN_LOCAL_PROFILE": "0", "KAIZEN_HABILIDADES_PILOTO": "1"}):
            self.assertEqual(select_skill(self.messages()), "")

    def test_prompt_injection_is_not_duplicated(self):
        cfg = SimpleNamespace(agent=SimpleNamespace(default_system_prompt="Identidade"), memory_files=None, system_prompt=None)
        with patch.dict(os.environ, {"KAIZEN_LOCAL_PROFILE": "1", "KAIZEN_HABILIDADES_PILOTO": "1"}):
            result = _ensure_identity_prompt(self.messages(), cfg)
            self.assertEqual(result[0].text.count("Habilidade local: revisão semanal"), 1)
            again = _ensure_identity_prompt(result, cfg)
            self.assertEqual(again[0].text.count("Habilidade local: revisão semanal"), 1)

    def test_agent_receives_skill_context(self):
        class Agent:
            _model = "test"
            def run(self, input, context):
                self.received = context.conversation.messages
                return AgentResult(content="ok", turns=1)
        agent = Agent()
        request = ChatCompletionRequest(model="test", messages=[ChatMessage(role="user", content="revisão semanal")])
        with patch.dict(os.environ, {"KAIZEN_LOCAL_PROFILE": "1", "KAIZEN_HABILIDADES_PILOTO": "1"}):
            result = _handle_agent(agent, "test", request)
        self.assertEqual(result.choices[0].message.content, "ok")
        self.assertIn("Habilidade local: revisão semanal", agent.received[0].text)

    def test_direct_engine_receives_skill(self):
        class Engine:
            def generate(self, messages, **kwargs):
                self.messages = messages
                return {"content": "ok"}
        engine = Engine()
        req = ChatCompletionRequest(model="test", messages=[ChatMessage(role="user", content="planejamento semanal")])
        cfg = SimpleNamespace(agent=SimpleNamespace(default_system_prompt="Identidade"), memory_files=None, system_prompt=None)
        with patch.dict(os.environ, {"KAIZEN_LOCAL_PROFILE": "1", "KAIZEN_HABILIDADES_PILOTO": "1"}):
            response = _handle_direct(engine, "test", req, app_config=cfg)
        self.assertEqual(response.choices[0].message.content, "ok")
        self.assertIn("Habilidade local: revisão semanal", engine.messages[0].text)

    def test_stream_receives_skill(self):
        class Engine:
            async def stream(self, messages, **kwargs):
                self.messages = messages
                yield "ok"
        async def exercise():
            engine = Engine()
            req = ChatCompletionRequest(model="test", messages=[ChatMessage(role="user", content="revisão semanal")], stream=True)
            cfg = SimpleNamespace(agent=SimpleNamespace(default_system_prompt="Identidade"), memory_files=None, system_prompt=None)
            with patch.dict(os.environ, {"KAIZEN_LOCAL_PROFILE": "1", "KAIZEN_HABILIDADES_PILOTO": "1"}), patch("openjarvis.server.routes._uses_direct_cloud_router", return_value=False):
                response = await _handle_stream(engine, "test", req, app_config=cfg)
                chunks = [chunk async for chunk in response.body_iterator]
            self.assertTrue(any("ok" in chunk for chunk in chunks))
            self.assertIn("Habilidade local: revisão semanal", engine.messages[0].text)
        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
