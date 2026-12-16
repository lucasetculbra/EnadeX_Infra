"""Aquecimento da API única do EnadeX logo depois que ela sobe.

1. Espera a API (/api/health) e a borda (/nginx-health) responderem.
2. Chama, pela borda, as rotas que não dependem das bases em memória (ENADE-Time): respondem em menos de 1 s e deixam
   o painel pronto enquanto o resto carrega.
3. Carrega as bases para a memória com rotas baratas, chamadas direto na API e em série: EduCluster (arq3 + arq4,
   ~490 mil linhas cada, ~110 s a frio) e E-XplainENADE (13 tabelas).
4. Chama cada rota pesada UMA vez pela borda (nginx). Ela calcula a resposta, e a borda a guarda no cache.

As listas têm o endereço EXATO que o site pede ao abrir cada página, com os parâmetros: a chave do cache é o endereço
inteiro, e "estabilidade" não aproveita "estabilidade?rodadas=20". Foram medidas no navegador em 15/12/2026, nas 25
páginas do sitemap. Para conferir depois de mudar o site: ferramentas/cache.mjs ("Cache sem falhas" no RUNBOOK).

Cada rota pesada é calculada uma vez só. Em 05/11/2026, a versão anterior chamava tudo direto e depois pela borda: o
segundo cálculo dos clusters de estudantes, sobre a memória já fragmentada, estourava o limite do container.
Se a borda não responder, a rota é chamada direto na API.

Erros só vão para o log; o aquecimento nunca derruba a API. Para trocar a lista da etapa 4: WARMUP_PATHS (separada
por espaço).
"""
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.getenv("WARMUP_BASE", "http://127.0.0.1:8000")
EDGE = os.getenv("WARMUP_EDGE", "http://edge:8080")

# Etapa 2: ENADE-Time. Cada rota é uma consulta curta ao banco.
RAPIDAS = [
    "/api/enade-time/analises/resumo-anual",
    "/api/enade-time/analises/resumo-regiao",
    "/api/enade-time/analises/resumo-uf",
    "/api/enade-time/analises/resumo-ies?limit=20&min_cursos=1",
    "/api/enade-time/analises/resumo-anual?co_regiao=1",
    "/api/enade-time/analises/resumo-anual?co_regiao=2",
    "/api/enade-time/analises/descritiva",
    "/api/enade-time/analises/registros?page=1&page_size=50",
    "/api/enade-time/benchmark/comparativo?apenas_validas=true",
    "/api/enade-time/benchmark/execucoes?apenas_validas=true",
    "/api/enade-time/benchmark/metricas?apenas_validas=true",
    "/api/enade-time/benchmark/carga",
    "/api/enade-time/dim/regioes",
    "/api/enade-time/dim/ufs",
    "/api/enade-time/dim/anos",
    "/api/enade-time/dim/grupos",
    "/api/enade-time/dim/modalidades",
    "/api/enade-time/dim/categorias-adm",
    "/api/enade-time/dim/organizacoes-academicas",
]

# Etapa 3: rotas leves que forçam a carga das bases (o cálculo em si é desprezível).
CARGA = [
    "/api/educluster/areas",
    "/api/e-xplainenade/dataset/resumo",
]

# Etapa 4: o que as outras páginas pedem ao abrir. Primeiro as leves, que a home usa; depois as que mais ocupam memória
# (por estudante), na ordem que cabe no limite do container; por último, as que só custam processador.
PADRAO = [
    "/api/educluster/areas",
    "/api/e-xplainenade/dataset/resumo",
    "/api/multienade/relatorio-associacao",
    "/api/multienade/relatorio-cluster",
    "/api/multienade/relatorio-regressao",
    "/api/multienade/relatorio-shap",
    "/api/e-xplainenade/opcoes",
    "/api/educluster/dimensoes",
    "/api/educluster/espacos-desempenho",
    "/api/educluster/cursos",
    "/api/educluster/cursos/clusters",
    "/api/educluster/estudantes/clusters",
    "/api/educluster/estudantes/calibracao",
    "/api/educluster/estudantes/discursivas",
    "/api/educluster/estudantes/amostra?n=3000",
    "/api/educluster/cursos/discrepantes?limiar=1&limite=4000",
    "/api/educluster/cursos/clusters/estabilidade?k=3&rodadas=20",
    "/api/educluster/cursos/clusters/estabilidade?rodadas=20",
    "/api/educluster/cursos/comparacao-tradicional?tolerancia=0.5",
    "/api/educluster/cursos/dimensoes-desempenho?alvo=NT_CE",
]


def log(msg: str) -> None:
    print(f"[warmup] {msg}", file=sys.stdout, flush=True)


def get(url: str, timeout: float, silencioso: bool = False) -> tuple[int, float]:
    inicio = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            resp.read()
            return resp.status, time.monotonic() - inicio
    except urllib.error.HTTPError as erro:
        return erro.code, time.monotonic() - inicio
    except Exception as erro:  # noqa: BLE001 (o aquecimento nunca pode derrubar nada)
        if not silencioso:
            log(f"falha em {url}: {type(erro).__name__}")
        return 0, time.monotonic() - inicio


def esperar(url: str, limite_s: float) -> bool:
    # Enquanto o serviço sobe, a conexão é recusada: isso não é erro e não vai para o log.
    fim = time.monotonic() + limite_s
    while time.monotonic() < fim:
        status, _ = get(url, timeout=3, silencioso=True)
        if status == 200:
            return True
        time.sleep(2)
    return False


def pela_borda(caminhos: list[str]) -> None:
    for caminho in caminhos:
        status, segundos = get(f"{EDGE}{caminho}", timeout=300)
        if status == 0:  # borda fora do ar: calcula direto, sem cache
            status, segundos = get(f"{BASE}{caminho}", timeout=300)
        log(f"borda {status} {segundos:6.1f}s {caminho}")


def main() -> None:
    if not esperar(f"{BASE}/api/health", 180):  # o uvicorn leva ~20 s para importar os 4 módulos
        log("a API não respondeu ao /api/health em 180 s; aquecimento cancelado")
        return
    com_borda = esperar(f"{EDGE}/nginx-health", 60)
    if not com_borda:
        log("a borda não respondeu em 60 s; as rotas serão chamadas direto na API, sem encher o cache")
    inicio = time.monotonic()
    pela_borda(RAPIDAS)
    log(f"ENADE-Time pronto em {time.monotonic() - inicio:.0f}s")

    for caminho in CARGA:
        status, segundos = get(f"{BASE}{caminho}", timeout=300)
        log(f"base  {status} {segundos:6.1f}s {caminho}")
    log(f"bases carregadas em {time.monotonic() - inicio:.0f}s")

    pela_borda(os.getenv("WARMUP_PATHS", "").split() or PADRAO)
    log(f"aquecimento concluído em {time.monotonic() - inicio:.0f}s (cache de borda {'preenchido' if com_borda else 'vazio'})")


if __name__ == "__main__":
    main()
