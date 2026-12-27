# Plano Mestre de Ação — Alpha Design Agent

Baseado integralmente em `docs/engenharia/ALPHA_GUIA_MESTRE.md` (GM-01 v1.0).

## Ordem de Execução e Dependências

| Fase | Prioridade | Escopo | Referências | Critério de Saída | Status |
|---|---|---|---|---|---|
| **M0** | P0 | Baseline e inventário do código atual | R01–R05, R08 | HEAD, versões, matriz e suíte offline registrados | **CONCLUÍDO** |
| **M1** | P0 | Context Contract único, isolamento leitura/escrita/preview e evidência mínima | R01–R03, R06–R08 | Todos os testes de isolamento (T01–T09) e regressão aprovados | **EM ANDAMENTO** |
| **M2** | P0 | EvidenceRecord/ClaimRecord tipados e trace | R03–R05, R08–R11 | Zero falso sucesso crítico; trace reconstruível | PENDENTE |
| **M3** | P0 | Diagnóstico causal e autocorreção real (loop ADK) | R02, R06, R07, R12–R15 | Fixture inédita corrigida e revalidada; rollback seguro | PENDENTE |
| **M4** | P1 | Engenharia frontend e inteligência visual (Playwright + estilos computados) | R09–R11, R16–R23 | Desktop/mobile, interações, screenshots frescos | PENDENTE |
| **M5** | P1 | Pesquisa e verificação de afirmações (CoVe leve, SSRF) | R24–R30 | Fonte morta/contraditória tratada; sem claims sem fonte | PENDENTE |
| **M6** | P1 | Raciocínio adaptativo e decisão (Decision Record) | R12–R14, R29–R34 | Roteamento por complexidade e confiança calibrada | PENDENTE |
| **M7** | P1 | Criatividade aplicada (Diverge → Ground → Converge) | R21–R23, R27, R35–R37 | Avaliação humana de diversidade e viabilidade | PENDENTE |
| **M8** | P1 | Memória e aprendizado verificável (SQLite/ADK) | R06, R38–R48 | Transferência e isolamento entre sessões/projetos | PENDENTE |
| **M9** | P2 | Eficiência, consistência e expansão do ACB (120 cenários) | R04–R05, R34, R49–R52 | Ganho medido sem regressão crítica | PENDENTE |
