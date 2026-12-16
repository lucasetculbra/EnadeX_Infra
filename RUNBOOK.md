# RUNBOOK — EnadeX em produção

| | |
|---|---|
| Site | https://enadex.org. API em https://enadex.org/api e https://api.enadex.org; Swagger em https://api.enadex.org/docs |
| VPS | Hostinger KVM 2 (2 vCPU, 8 GB), Campinas, `187.127.29.195` / `2a02:4780:6e:f18a::1`, compartilhada com o projeto `n8n` |
| Projeto Docker | `enadex` no Docker Manager do hPanel; o compose é `deploy/docker-compose.yml` |
| Banco | Supabase do grupo (us-east-2), administrado pelo Paulo |

As operações abaixo citam o nome no hPanel e, entre parênteses, a ferramenta equivalente da API/MCP da Hostinger.

## Regras que não mudam

1. **O projeto `n8n` não é do EnadeX.** É de terceiros, está em produção, e o Traefik dele também serve o EnadeX. Ele
   nunca é parado, reiniciado, atualizado ou recriado, e o `.env` dele não é aberto.
2. **Segredos ficam só no hPanel** (Docker Manager → `enadex` → variáveis de ambiente). Nunca em repositório, issue,
   chat, log ou chamada de API.
3. **"Criar projeto" só no primeiro deploy.** `VPS_createNewProjectV1` substitui o projeto inteiro, compose e `.env`
   com os segredos. Testado em 05/11/2026: sem o parâmetro `environment`, o `.env` fica vazio. Depois do primeiro
   deploy, use só Atualizar, Reiniciar, Parar e Iniciar. Mudança no compose se faz pelo editor do projeto no hPanel.
4. **Restaurar snapshot ou backup da VPS também volta o `n8n` no tempo.** Só em último caso, combinado com o dono
   dele.
5. **Não ler o conteúdo do projeto pela API.** `VPS_getProjectContentsV1` devolve o `.env` em texto puro, com os
   segredos. Para ver o estado, use `VPS_getProjectContainersV1` e `VPS_getProjectLogsV1`.

## Operações do dia a dia

| Quero | Como | Tempo |
|---|---|---|
| Publicar nova versão do backend ou do frontend | GitHub → `EnadeX_Infra` → Actions → *Imagens do EnadeX* → *Run workflow* (veja antes "O que ainda não foi publicado"). Quando ficar verde, **Atualizar** o projeto `enadex` (`VPS_updateProjectV1`) | CI ~3 min + site fora ~45 s; ENADE-Time pronto em 10 s, o resto em ~2,5 min |
| Voltar uma versão | Actions → *Promover versão* (imagem + sha anterior), depois **Atualizar** | ~1 min + aquecimento ~2,5 min |
| Mostrar dados republicados no Supabase | **Reiniciar** o projeto (`VPS_restartProjectV1`): a API recarrega as bases e a borda esvazia o cache | aquecimento ~2,5 min |
| Trocar um segredo | Editar a variável no hPanel e **Atualizar**; só Reiniciar não aplica `.env` novo | aquecimento ~2,5 min |
| Tirar o site do ar | **Parar** o projeto (`VPS_stopProjectV1`); o `n8n` não é afetado | segundos |
| Ver o que está rodando | `VPS_getProjectContainersV1` (estado e health), `VPS_getProjectLogsV1`, `VPS_getMetricsV1` | — |

- **Atualizar** baixa as imagens `:main` e recria os containers que mudaram, inclusive por `.env` novo.
- **Reiniciar** para e sobe os mesmos containers, sem baixar imagem nem aplicar `.env`.

As versões publicadas ficam na aba Packages de https://github.com/lucasetculbra; a tag é o sha de 12 caracteres da fonte. Para
fixar uma versão sem o *Promover*, defina `API_TAG`, `WEB_TAG` ou `EDGE_TAG` no hPanel e Atualize.

### Versões em produção (a primeira linha é a atual; a de baixo é o rollback)

| Data | api | web | edge | O que entrou |
|---|---|---|---|---|
| 15/12/2026 | `0662ed9f0b08` | `fceb5956d139` | `cd50e8eeb3c8` | Backend #7 (conexão quebrada sai do pool e a causa vai para o log) e #8 (médias do ENADE-Time por curso-ano e nomes dos grupos 40 e 4004, D19 e D20), Frontend #3 (painel com os números e os textos do artigo) e este repositório (aquecimento com os endereços exatos do site) |
| 08/12/2026 | `419c26dc6770` | `4c7a3c7b4158` | `2da413580593` | Backend `419c26d` (EduCluster: prompt para o público leigo e as 8 descrições que o site mostra geradas de novo; trio e par, só pela API, sem mudança). Web e borda sem mudança de código, só imagem nova |
| 05/12/2026 | `8a2bcb53c76a` | `4c7a3c7b4158` | `09a0f2ba033e` | Backend #3, #4 e #5 (10 descrições versionadas, Gemini pelo `google-genai`, texto do teste F, Dockerfile avulso do ENADE-Time), Frontend #2 (og:image absoluto, robots, sitemap, repositórios, CI de testes) e este repositório (smoke tests, checagem de tipos) |
| 26/11/2026 | `9a64cc6c133e` | `17f02de2560f` | `b8535a67f130` | Estatística descritiva por curso-ano (Backend #1, Frontend #1) |

Snapshot da VPS antes do deploy de 15/12/2026: `514520` (vale até 17/12/2026 01:33Z).

### O que ainda não foi publicado

Em 15/12/2026, a `main` do backend e a `master` do frontend têm commits do E-XplainENADE (correções pedidas pela banca,
14/12) que não estão em produção. O *Run workflow* com os valores padrão os publica junto. Combine antes com o autor;
para publicar sem eles, informe em `backend_ref` e `frontend_ref` o SHA completo do commit desejado, como foi feito
nesse deploy.

- A tag da web é o sha do frontend: um build novo da mesma fonte reaponta a mesma tag para outra imagem, com o mesmo
  código.
- Um build novo da borda gera imagem nova; no Atualizar, a `edge` é recriada e o cache de 7 dias se esvazia.
- Num deploy que só muda o que a API devolve (por exemplo, as descrições do EduCluster), confira em
  `VPS_getProjectContainersV1` que a `edge` ganhou id novo. Se não ganhou, Reinicie o projeto; sem isso, a borda serve
  a resposta antiga por até 7 dias.

## Primeiro deploy

Pré-requisitos:

- [ ] Paulo: chave de serviço antiga revogada e `REVOKE` da `truncar_tabela` aplicado (`COMUNICADO_SEGURANCA.md`).
- [ ] CI verde nas 3 imagens.
- [ ] Os 3 pacotes do GHCR públicos, para a VPS baixar sem login. Eles herdam a visibilidade do repositório
      público; confira com `docker pull` sem login.
- [ ] Snapshot da VPS (`VPS_createSnapshotV1`). A Hostinger guarda um só, e um novo substitui o anterior.
- [ ] Linha de base do `n8n`: healthz 200 e containers `Up`.

Passos:

1. **DNS** (zona `enadex.org`, `DNS_updateDNSRecordsV1`):

   | Nome | Tipo | Valor | TTL |
   |---|---|---|---|
   | `@` | A | `187.127.29.195` (substitui o estacionamento `2.57.91.91`) | 300 |
   | `api` | CNAME | `enadex.org` | 300 |
   | `www` | CNAME | `enadex.org` (já existe) | — |
   | `@` | CAA | `0 issue "letsencrypt.org"` | 3600 |

   **Sem `AAAA`, de propósito.** O Docker desta VPS repassa as conexões IPv6 por um proxy interno, e a origem
   chega ao Traefik como `172.18.0.1` (testado em 05/11/2026). Isso juntaria todos os visitantes IPv6 num único limite
   de taxa da borda. Só IPv4 preserva o IP real, e clientes só IPv6 chegam pelo NAT64 da operadora. Para voltar o
   IPv6, seria preciso ligar o IPv6 no Docker e na rede do Traefik, ou seja, mexer no projeto `n8n`.

   Espere a propagação **antes** do passo 2, para o Let's Encrypt validar na primeira tentativa:
   `nslookup enadex.org 1.1.1.1`, `nslookup enadex.org 8.8.8.8` e `nslookup api.enadex.org 1.1.1.1` devem responder
   `187.127.29.195`. Depois de 24 h estável, suba o TTL para 3600.
2. **Criar o projeto** `enadex` com o conteúdo de `deploy/docker-compose.yml` e as variáveis de
   `deploy/.env.example` (tags `main`, `SUPABASE_URL` com a referência do projeto, segredos vazios).
3. **Segredos:** o responsável preenche no hPanel; a lista está na seção *Segredos*.
4. **Atualizar** o projeto: aplica o `.env` e recria os containers.
5. **Acompanhar** com `VPS_getProjectContainersV1` até os três ficarem `healthy`.
   - A API fica `healthy` em ~20 s, mas o aquecimento leva cerca de 3,5 min. No teste de 04/11/2026 foram 205 s, dos
     quais 116 s só para a base do EduCluster.
   - Até o aquecimento terminar, as rotas do EduCluster demoram; as demais respondem normalmente.
   - Nos logs da `api`, o aquecimento imprime `status tempo rota` e termina com `cache de borda preenchido`.
6. **Verificar** (próxima seção) e conferir o `n8n` de novo: healthz 200 e containers `Up`.

## Verificação

```sh
curl -sI https://enadex.org/ | head -n 1                                    # HTTP/2 200
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' https://www.enadex.org/enade-time   # 301 → https://enadex.org/enade-time
curl -s https://enadex.org/api/health                                       # {"status":"ok"}
curl -s https://enadex.org/api/enade-time/health                            # "fonte": "supabase"
curl -s -o /dev/null -w '%{http_code} %{size_download} B\n' https://enadex.org/api/multienade/relatorio-regressao
curl -s -o /dev/null -w '%{http_code} %{size_download} B\n' https://enadex.org/api/educluster/cursos
curl -sI https://enadex.org/api/educluster/areas | grep -i x-cache          # MISS na 1ª vez, HIT depois
curl -sI -H 'Accept-Encoding: br' https://enadex.org/ | grep -iE 'content-encoding|strict-transport'

# Bloqueios (403) e limite de taxa (deve aparecer 429)
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://enadex.org/api/multienade/reprocessar/teste
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://enadex.org/api/e-xplainenade/dataset/refresh
curl -s -o /dev/null -w '%{http_code}\n' 'https://enadex.org/api/educluster/areas?forcar=true'
seq 1 120 | xargs -P 60 -I{} curl -s -o /dev/null -w '%{http_code}\n' https://enadex.org/api/health | sort | uniq -c
# (no Windows o xargs não chega a 20 req/s; rode do Linux/WSL ou com um cliente de threads)

# Tempo até o primeiro byte. Metas: HTML < 200 ms; GET de API em cache < 100 ms
curl -s -o /dev/null -w 'TTFB %{time_starttransfer}s\n' https://enadex.org/
curl -s -o /dev/null -w 'TTFB %{time_starttransfer}s\n' https://enadex.org/api/educluster/areas

# Descrições por IA do EduCluster: as 10 que o site pode pedir vêm do arquivo versionado ("disponivel": true)
for q in "" "?k=2" "?k=4" "?k=5" "?k=6" "?k=7" "?k=8"; do
  curl -s "https://enadex.org/api/educluster/cursos/clusters/descricao$q" | grep -o '"disponivel":[a-z]*'
done
for e in objetivo_discursivo trio par; do
  curl -s "https://enadex.org/api/educluster/estudantes/clusters/descricao?espaco=$e" | grep -o '"disponivel":[a-z]*'
done

# Prévia de link e indexação
curl -s https://enadex.org/ | grep -o 'property="og:image" content="[^"]*"'   # https://enadex.org/img/og-image.png
curl -s -o /dev/null -w '%{http_code}\n' https://enadex.org/robots.txt          # 200
curl -s -o /dev/null -w '%{http_code}\n' https://enadex.org/sitemap.xml         # 200
```

- As duas rotas de dados (MultiENADE e EduCluster) devem voltar 200 com mais de 200 B: é a prova de que a chave de
  serviço chegou ao container. No MultiENADE, um erro chega como HTTP 200 com `{"erro": ...}` curto.
- Suíte e2e do ENADE-Time contra produção (no repositório do backend):

  ```sh
  cd enade_time/tools/e2e_frontend
  BASE_URL=https://enadex.org API_URL=https://enadex.org/api/enade-time npm run funcional
  BASE_URL=https://enadex.org API_URL=https://enadex.org/api/enade-time npm run acessibilidade
  ```

  A `degradacao` derruba o Postgres local e não se aplica à produção.

### Cache sem falhas

Depois do aquecimento, toda chamada `GET` à API feita ao abrir uma página tem de sair do cache (`X-Cache: HIT`). A chave
do cache é o endereço inteiro, com os parâmetros, e a lista fica em `api/warmup.py`. Se o site passar a pedir um endereço
novo, acrescente-o lá; sem isso, o primeiro visitante depois de um deploy espera o cálculo. Em 15/12/2026, três rotas do
EduCluster estavam fora da lista, e uma delas levou 48 s para responder.

Para conferir (abre as páginas do sitemap num navegador e acusa cada chamada fora do cache):

```sh
cd ferramentas && npm install && npm run cache
```

Rode com a rede livre: um download em paralelo parece lentidão do site.

## Segredos

| Variável | O que é | Quem fornece |
|---|---|---|
| `SUPABASE_URL` | Referência do projeto Supabase, sem `https://` nem `.supabase.co`. Não é segredo, mas fica fora deste repositório público | Paulo |
| `SUPABASE_KEY` | Chave de serviço. As tabelas do MultiENADE, do EduCluster e do E-XplainENADE têm RLS sem policy | Paulo |
| `ENADE_TIME_DB_URL` | DSN do papel somente leitura `enade_time_reader` pelo Session Pooler (porta 5432) | Lucas |
| `EXPLAINENADE_REFRESH_TOKEN` | Token aleatório da recarga do E-XplainENADE (a rota fica bloqueada na borda de qualquer forma) | gerar: `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `GEMINI_API_KEY` | **Fica vazia em produção** (decisão de 05/12/2026). As 10 descrições por IA que o site pode pedir vêm versionadas no backend (`educluster/descricoes/`). Com a chave, qualquer visitante geraria textos pagos variando `n_minimo` e `k` na API pública | ninguém: texto novo se gera fora da produção (README do EduCluster) e entra por commit |

**Rotação:** cole o valor novo no hPanel, Atualize e verifique as rotas de dados. Só então revogue o antigo.

O CI não usa segredo nenhum. O backend e o frontend (`EnadeX/EnadeX_Backend` e `EnadeX/EnadeX_Frontend`) são
públicos e são lidos sem credencial. Se um deles voltar a ser privado, o job correspondente falha no checkout.

## Caches e dados

- **Borda (nginx, em memória):**
  - todo `GET /api/*` fica em cache por 7 dias; os `/health`, por 15 s;
  - só respostas HTTP 200 entram no cache, e as respostas curtas do MultiENADE (erro com HTTP 200) ficam de fora;
  - o cache ocupa no máximo 64 MB; passando disso, sai a entrada menos usada;
  - se a API cair, a borda continua servindo o que já está em cache;
  - Reiniciar o projeto esvazia o cache. Por isso a validade é longa: dado republicado = reiniciar.
- **Pico de memória:** com as bases carregadas, a API ocupa ~2 GiB, e os cálculos do EduCluster somam picos. Com
  limite de 3 GiB, ela caiu no aquecimento em 05/11/2026. O limite certo é 4,5 GiB (`memory: 4608M` na `api`), e o
  aquecimento calcula cada rota uma vez.
  - **Conferir:** `VPS_getProjectContainersV1` → `memory_total` da `enadex-api-1` deve ser 4831838208.
  - **Em 05/12/2026, e de novo em 08/12/2026, ainda estava errado no hPanel:** a `api` com 3 GiB (3221225472) e a
    `edge` com 4,5 GiB, porque a edição de 05/11 foi feita no serviço errado. A API reiniciou por volta de 03/12.
  - **Como corrigir:** no editor do projeto, a linha abaixo de `cpus: "1.50"` da `api` passa a `memory: 4608M`, e a
    `edge` volta a `memory: 256M`. Salvar recria o projeto (aquecimento ~2,5 min).
- **API:** as bases ficam em memória, sem validade por tempo, e são recarregadas a cada partida pelo aquecimento
  (`api/warmup.py`). Dados novos no Supabase aparecem depois de Reiniciar.
- **Descrições por IA do EduCluster:** vêm na imagem (`educluster/descricoes/`, um JSON por contexto, com o modelo que
  gerou o texto). A chave do arquivo é o SHA-256 do contexto: se os dados do EduCluster forem republicados e os
  resultados mudarem, as chaves mudam e as descrições precisam ser geradas de novo e commitadas. Sem isso, a página
  mostra "indisponível".
- **Volume `educluster_cache`:** só o parquet da origem local, que a produção não usa. Pode ficar vazio.

## Rotas bloqueadas na borda

| Rota | Por quê | Como fazer o que ela fazia |
|---|---|---|
| `POST /api/multienade/reprocessar/*` | Retreina modelos e trunca/regrava tabelas com a chave de serviço, sem autenticação | Rodar o reprocessamento fora da produção (máquina do grupo) e depois Reiniciar |
| `POST /api/e-xplainenade/dataset/refresh` | Recarrega as 13 tabelas do módulo | Reiniciar o projeto faz o mesmo |
| `?forcar=true` nas descrições do EduCluster | Ignora o texto versionado e tentaria gerar outro (chamada paga ao Gemini; em produção não há chave) | Gerar fora da produção e commitar em `educluster/descricoes/` |

## Limites que protegem o projeto vizinho

| Serviço | CPU | Memória | Observação |
|---|---|---|---|
| api | 1,5 | 4,5 GB | `oom_score_adj` 500: em falta de memória, o kernel encerra a API antes do `n8n` |
| web | 0,5 | 512 MB | — |
| edge | 0,5 | 256 MB | Cache em tmpfs de até 256 MB |

- Logs em json-file, até 10 MB × 3 arquivos por container.
- Metas 24 h depois de cada mudança grande (`VPS_getMetricsV1`): CPU média < 30 % e RAM < 5 GB.

## Problemas comuns

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| 404 do Traefik em `enadex.org` | Borda fora do ar ou fora da rede `n8n_default` | `VPS_getProjectContainersV1`: a `edge` está `Up`? Os logs dela mostram as requisições? |
| Certificado inválido (`TRAEFIK DEFAULT CERT`) | DNS ainda não propagado quando o Traefik pediu o certificado | Conferir os `nslookup` e Reiniciar o projeto: o Traefik relê os rótulos e pede de novo |
| 502 ou 504 em `/api` | API reiniciando ou aquecendo | Aguardar `healthy`; ver os logs da `api` |
| `api` com “Up poucos segundos” sem ninguém ter reiniciado | Falta de memória (OOM): picos de cálculo do EduCluster acima do limite do container | Ver a memória em `VPS_getProjectContainersV1`. O limite é 4,5 GiB e o normal é ~2 GiB. Enquanto a API volta, a borda serve o que já está em cache |
| 503 em `/api/enade-time/*` | DSN do leitor errado ou Supabase pausado | Conferir `ENADE_TIME_DB_URL`; ver o painel do Supabase |
| `{"erro": ...}` no MultiENADE ou 500 no EduCluster | Chave de serviço inválida ou revogada | Conferir `SUPABASE_KEY` no hPanel e Atualizar |
| 429 para visitante legítimo | Limite por IP baixo para o uso real | Ajustar `limit_req` em `edge/nginx.conf`, publicar a borda e Atualizar |
| Supabase pausado | O plano gratuito pausa após 7 dias sem uso | O Paulo reativa no painel; o tráfego do site evita a pausa |
| `InconsistentVersionWarning` (StandardScaler, PCA, KMeans) no log da `api` | Modelos do EduCluster salvos com scikit-learn 1.9.0; a imagem usa 1.9.1, a versão dos modelos do MultiENADE | Aviso conhecido, de patch, sem efeito nas rotas (testado em 04/11/2026). Correção: salvar de novo os `.joblib` do EduCluster com 1.9.1 |
