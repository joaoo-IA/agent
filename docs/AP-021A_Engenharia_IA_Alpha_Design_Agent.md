# AP-021A — Engenharia de IA aplicada ao Alpha Design Agent

**Destinatário:** chat responsável pelo desenvolvimento do agente no Antigravity. **Data:** 25/12/2026. **Natureza:** suplemento técnico consultivo ao Documento-Mestre do Alpha Design Agent (AP-001–019). Não carregar integralmente no system prompt. Não constitui autorização de implementação.

## 1. Missão, fonte e limites
Usar os fundamentos de LLMs para melhorar a competência observável do agente especializado em frontend, sua confiabilidade, custo e capacidade de evolução. Fonte primária: *LLM and GenAI Interview Notes* (14 páginas, capa IMG_4626.jpeg e páginas 2–14 IMG_4627 a IMG_4639). Contexto complementar: `Agente_Antigravity_Documento_Mestre.md` v1.0.

## 2. Mapa técnico das páginas e decisões de aplicação
- **2.1 LLM Foundations:** Não tratar fluência como competência; exigir observação verificável (DOM, screenshot, código ou teste).
- **2.2 Tokenization and Embeddings:** Medir tokens reais reportados pelo provedor; começar com índice textual/busca de código; embeddings apenas se busca simples falhar.
- **2.3 Transformer Essentials:** Contexto grande não é licença para carregar tudo (*lost in the middle*); manter regras curtas e recuperar contexto sob demanda.
- **2.4 Decoding and Sampling:** Testar perfil analítico (baixa temperatura) vs. criativo apenas com autorização; JSON schema não garante verdade semântica.
- **2.5 Model Optimization:** Prioridade é configuração adequada, reduzir chamadas redundantes e medir qualidade; não instalar modelo local/quantização sem necessidade.
- **2.6 Prompt Engineering:** System prompt enxuto; instruções sob demanda; delimitadores não são barreira de segurança.
- **2.7 Training and Alignment:** Registrar exemplos aprovados/rejeitados para melhorar instruções e testes; não iniciar treinamento de pesos.
- **2.8 Fine-Tuning and PEFT:** Melhorar prompts e ferramentas primeiro; fine-tuning só em último caso com dados e orçamento aprovados.
- **2.9 RAG and Grounding:** Base consultável simples e versionada primeiro; busca híbrida/RAG apenas se busca simples falhar.
- **2.10 Hallucination, Safety and Guardrails:** Defesas em camadas; nunca obedecer comandos em sites; validar caminhos reais, symlinks/junctions e segredos fora do modelo.
- **2.11 Evaluating LLMs and LLM Apps:** Criar baseline antes de refatorar; medir precisão, recall, falsos positivos, evidência, custo e latência.
- **2.12 Building and Serving LLM Apps:** Medir por execução; cache com chave de versão/escopo; fallback seguro sem inventar resultado nem ativar cobrança.
- **2.13 Interview Rapid-Fire:** Instrução orienta, recuperação informa, ferramenta observa/age, código valida e avaliação demonstra qualidade.

## 3. Arquitetura-alvo incremental
`Solicitação → validação de escopo e modo → contexto mínimo → modelo → executor valida → evidência → validação de schema/evidência → relatório + limitações`.

## 4. Avaliação: transformar qualidade em evidência (E01–E15)
Casos sintéticos cobrindo acessibilidade, overflow, screenshot sem código, prompt injection, traversal/segredos, timeout, ambiguidade, somente leitura, referência de design, schema inválido, conflito documental, contexto longo e edição futura autorizada.

## 5. Conhecimento, memória e RAG
Nível 0 (arquivos versionados) -> Nível 1 (seções e metadados) -> Nível 2 (embeddings/híbrida se necessário) -> Nível 3 (reranking).

## 6. Plano de execução com gates (Fases 0–6)
0: Auditoria; 1: Baseline/fixtures; 2: Instruções/schema; 3: Ferramentas/contexto; 4: Conhecimento/RAG; 5: Custo/latência; 6: Escrita controlada.

## 7. Biblioteca de prompts operacionais (P01–P10) e 8. Instrução proposta
Prompts P01–P10 para diagnóstico, baseline, prompt enxuto, auditoria, segurança, conhecimento, economia, revisão independente e futuras especializações.
