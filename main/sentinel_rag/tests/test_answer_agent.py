import unittest
from datetime import datetime

from agents.answer_agent import _coverage_guidance, _grounding_refusal
from core.models import DocumentMetadata, RetrievedChunk


def _chunk(source: str, content: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"{source}-1",
        content=content,
        metadata=DocumentMetadata(
            doc_id=f"{source}-1",
            source=source,
            timestamp=datetime(2024, 1, 1),
            authority_score=0.9,
            access_level=1,
            chunk_index=0,
        ),
    )


class CoverageGuidanceTests(unittest.TestCase):
    def test_guidance_separates_bios_firmware_from_os_updates(self) -> None:
        chunks = [
            _chunk(
                "proactive-maintenance.pdf",
                "Service includes: Upgrade or update of the server or storage BIOS, firmware, and/or drivers.",
            ),
            _chunk(
                "proactive-maintenance.pdf",
                "Service Does Not include: OS Updates (e.g. Service Pack updates, Security Updates).",
            ),
        ]

        guidance = _coverage_guidance(
            "Does our Proactive Maintenance agreement cover firmware and BIOS updates?",
            chunks,
        )

        self.assertIn("explicit scope language", guidance)
        self.assertIn("Do not infer that one excluded category also excludes a different included category.", guidance)
        self.assertIn("If BIOS/firmware updates are explicitly included, say that clearly even if OS updates are separately excluded.", guidance)
        self.assertIn("Relevant inclusion statements:", guidance)
        self.assertIn("Relevant exclusion statements:", guidance)


class GroundingRefusalTests(unittest.TestCase):
    def test_refuses_out_of_scope_product_question(self) -> None:
        chunks = [
            _chunk(
                "proactive-maintenance.pdf",
                "Service includes: Upgrade or update of the server or storage BIOS, firmware, and/or drivers.",
            ),
            _chunk(
                "alienware-manual.pdf",
                "To access BIOS setup, press F2 during startup and follow the on-screen prompts.",
            ),
        ]

        refusal = _grounding_refusal(
            "What about the BIOS and firmware of MacBook Air?",
            chunks,
        )

        self.assertEqual("Insufficient information in the knowledge base.", refusal)

    def test_allows_grounded_dell_scope_question(self) -> None:
        chunks = [
            _chunk(
                "proactive-maintenance.pdf",
                "For Dell PowerEdge servers, Service includes upgrade or update of the server BIOS, firmware, and/or drivers.",
            ),
        ]

        refusal = _grounding_refusal(
            "Does proactive maintenance cover BIOS and firmware for Dell PowerEdge servers?",
            chunks,
        )

        self.assertEqual("", refusal)


if __name__ == "__main__":
    unittest.main()
