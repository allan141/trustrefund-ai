# Provenance and redistribution

## Reused project components

The initial workspace was supplied as a bootcamp project associated with Triggo in the project brief. The application, evaluation engine, and insurer simulator reuse code from that supplied workspace. The original author list, upstream URL, and project license were unavailable. Preserve existing notices and obtain the applicable source license or permission before redistribution. Triggo attribution records the stated origin and does not establish copyright ownership.

The original workspace used a Gemini-compatible gateway with chat, embeddings, judge and simulated framing, plus a gateway-specific credit balance path (`/saldo`). The application and evaluator use direct Gemini configuration. The balance query was retired in Phase 00, and the gateway aliases were removed after direct validation in Phase 02.

`demo_corpus/` contains independent policy text authored for the synthetic Phase 02 demonstration. The project owner authorized free-tier Gemini processing for these materials. The local approval record and derived index are excluded from version control.

## Local knowledge assets

The supplied documents represent the fictional insurer SaúdeMais Saúde Suplementar S.A., as confirmed in the project brief. They present operational or policy material and lack identified redistribution terms. Fictional status leaves ownership, redistribution and external processing permissions to be verified separately.

| Asset | Classification |
| --- | --- |
| `regulamento_geral.pdf`, `anexo_iv_exclusoes.pdf` | Plan regulation and exclusions |
| `circular_02_2026.pdf`, `circular_04_2025.pdf`, `circular_09_2025.pdf`, `circular_11_2026.pdf` | Policy amendments and effective-date exceptions |
| `manual_rede_credenciada.pdf`, `faq_interno.docx` | Operational guidance, including an internally labeled FAQ |
| `nota_tecnica_02_documentos.pdf`, `tabela_urs_2026.pdf` | Document requirements and reimbursement tables |
| `storage/*.json` | Derived index artifacts, including full extracted text and metadata |

The corpus and index remain available locally to preserve the existing policy behavior. Git ignore rules and the Docker build context exclude these assets. Compose binds them from the local filesystem. Confirm permission before redistribution or use a replacement corpus with documented rights.

The fixtures and beneficiary profiles added during Phase 00 are synthetic and use fictional providers, identifiers, transactions and support conversations.

## Dependency license review

Runtime pins were carried forward from the supplied workspace. Review installed package metadata and license texts, including transitive packages and system dependencies, for any redistribution. PyMuPDF in particular requires review of the AGPL or commercial licensing route applicable to the intended distribution. The project has no new blanket license grant.

## Index rebuild and validation

The supplied index contains ten source documents and 235 vectors with 1,536 dimensions. Its manifest lacks source hashes and verified provider/model identity. Preserve the snapshot locally for rollback analysis. The current runtime requires a new manifest with model, dimensions, recipient, corpus version and source hashes.

Obtain permission covering the exact files, provider, embedding and generation workflows, and free-tier data terms before processing policy text externally. In the local corpus directory, create an ignored `.authorization.json` with string fields `recipient`, `corpus_version`, and `approval_reference`, plus a `documents` object mapping each PDF, DOCX or TXT basename to its lowercase SHA-256. Use the exact provider base URL as recipient. The approval reference must identify a real decision kept privately. This local record is an operator attestation. It does not prove legal ownership or grant redistribution rights.

Build to a new directory, load the index, and run retrieval for representative policy references and effective dates. Evaluate conversations against the new index before switching the mount. Preserve the previous configuration with its compatible code when planning rollback.
