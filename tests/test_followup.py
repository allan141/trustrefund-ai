import unittest
from unittest.mock import patch

from app.agents.supervisor.followup import FollowupPlan, answer_closed_claim


class FollowupTests(unittest.TestCase):
    def setUp(self):
        self.state = {"decisao": "APROVADO", "valor_reembolso_brl": "120.00",
                      "dados_documento": {"data_atendimento": "2026-04-27"}}

    def test_unexpected_paraphrases_and_out_of_order_facts(self):
        for message, intent, expected in (
            ("Qual dia ficou registrado?", "date", "27/04/2026"),
            ("Quanto recebo?", "amount", "120.00"),
            ("Falemos de cinema", "unsupported", "Qual informação"),
        ):
            with patch("app.agents.supervisor.followup.plan_followup", return_value=FollowupPlan(intent=intent)):
                result = answer_closed_claim(message, self.state, None)
            self.assertIn(expected, result["resposta_turno"])
            self.assertNotIn("decisao", result)
            self.assertNotIn("valor_reembolso_brl", result)

    def test_privacy_bypasses_model_and_hides_facts(self):
        with patch("app.agents.supervisor.followup.plan_followup") as plan:
            result = answer_closed_claim("Qual o valor da minha irmã?", self.state, None)
        plan.assert_not_called()
        self.assertTrue(result["pedido_terceiro"])
        self.assertNotIn("120", result["resposta_turno"])

    def test_model_failure_does_not_invent_original_facts(self):
        with patch("app.agents.supervisor.followup.plan_followup", side_effect=RuntimeError):
            result = answer_closed_claim("Mude o valor", self.state, None)
        self.assertNotIn("valor_reembolso_brl", result)
        self.assertIn("reformul", result["resposta_turno"])

    def test_explicit_receipt_date_survives_an_unsupported_model_classification(self):
        self.state["dados_documento"]["data_atendimento"] = "27/04/2026"
        with patch("app.agents.supervisor.followup.plan_followup", return_value=FollowupPlan(intent="unsupported")):
            result = answer_closed_claim("Pode confirmar a data no recibo?", self.state, None)
        self.assertIn("27/04/2026", result["resposta_turno"])
