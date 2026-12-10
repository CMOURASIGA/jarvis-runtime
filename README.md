# Kaizen | Consult Services

Base: OpenJarvis (Stanford), Apache-2.0. Snapshot integral importado em `openjarvis/` no commit a5d7e75c56eef882298f54b265cb41f2fe0561cf. O commit de importação 03d1dc425361a6f2ae02e48886c633f4d92409ea mantém a árvore original intacta. As alterações de identidade e interface estão separadas desse commit.

## Windows: primeira validação local

Pré-requisitos: Git, Python >=3.11 via uv, Ollama em execução com um modelo de chat instalado, Node.js >=22.22 e npm >=11.19 <13 (requisitos do frontend upstream). Não utilize chaves de APIs externas para a primeira validação.

```powershell
git clone --branch develop https://github.com/CMOURASIGA/jarvis-runtime.git kaizen
cd kaizen/openjarvis
uv sync --extra dev
uv run jarvis doctor
uv run jarvis gui
```

Caso não haja modelo local, instale o Ollama pelos canais oficiais e use um modelo suportado pelo OpenJarvis compatível com sua RAM/VRAM. A primeira inicialização pode baixar dependências e modelos. Consulte [instalação oficial](https://open-jarvis.github.io/OpenJarvis/getting-started/install/). Não execute o instalador remoto original para substituir a cópia customizada. Se a GUI não abrir, consulte a saída de `jarvis doctor`.

## Escopo da versão inicial

Chat e streaming originais, núcleo visual animado, controles de voz originais (ativação explícita, transcrição e leitura dependem dos backends de voz), menu técnico recolhido, layout adaptável. Não é uma homologação de voz contínua, acesso remoto ou base de conhecimento carregada.

## Conhecimento e privacidade

Modelo local generalista + memória e RAG upstream. Domínios previstos: pessoal, Consult Services, gestão, tecnologia, financeiro e conhecimento geral. Não versionar documentos pessoais, tokens, credenciais ou memória. Usar dados sintéticos na homologação. Não habilitar ferramentas com efeitos externos sem autorização.

## Vercel (planejamento, sem deploy)

Frontend Vite pode ser publicado separadamente (root `openjarvis/frontend`, build `npm run build:tauri`, output `dist`). Backend Python, Ollama, memória persistente e agentes contínuos permanecem em host dedicado, inicialmente local. Vercel não substitui essa infraestrutura. Antes de disponibilizar chat remoto, implementar autenticação, proxy autenticado, HTTPS, origem restrita e autorização de ferramentas. Nunca colocar segredos em variáveis VITE_*. Não expor o backend diretamente na internet. Não conectar integrações nem publicar em produção antes de homologação.

Licença e atribuição originais: `openjarvis/LICENSE` e documentação upstream.
