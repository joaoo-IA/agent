# Matriz de Rastreabilidade — Missão Consolidada 02 + 03

| Requisito | Metodologia | Arquivo | Função | Teste | Status |
|---|---|---|---|---|---|
| Evitar HTTP 410 em links DDG | Engenharia de ferramentas | `web_search.py` | `_normalize_url` | `test_1_ddg_uddg_redirect_unwrapped_prevents_410` | Implementado e verificado |
| Reduzir 403 em docs/Wiki | Engenharia de ferramentas | `web_search.py`, `document_reader.py` | `_validate_url`, `fetch_page_content` | `test_2_adaptive_recovery_falls_back_to_second_candidate_on_403` | Implementado e verificado |
| Recuperação adaptativa multi-fonte | Harness determinístico | `research_registry.py` | `verify_research_evidence_callback` | `test_2_adaptive_recovery_falls_back_to_second_candidate_on_403` | Implementado e verificado |
| Preservar `thought_signature` | Compatibilidade Gemini | `research_registry.py` | `verify_research_evidence_callback` | `test_2_adaptive_recovery_falls_back_to_second_candidate_on_403` | Implementado, aguardando validação real |
