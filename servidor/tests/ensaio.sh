#!/usr/bin/env bash
# Sobe o servidor com YouTube e LRCLIB de mentira, para olhar as telas e testar com o PC de verdade.
# Uso: ensaio.sh PASTA_DE_DADOS [arquivo de som]
set -e
aqui=$(cd "$(dirname "$0")" && pwd)
export CANTORIA_DADOS=$1 CANTORIA_SENHA=senha-de-teste CANTORIA_CHAVE_PC=chave-do-pc-de-teste
export FALSO_SOM=${2:-} CANTORIA_YTDLP="${PYTHON:-python3} $aqui/falso_ytdlp.py" CANTORIA_LRCLIB=http://127.0.0.1:8421
export NO_PROXY=127.0.0.1,localhost CANTORIA_PORTA=${PORTA:-8420}
mkdir -p "$1"
"${PYTHON:-python3}" "$aqui/falso_lrclib.py" & trap 'kill $!' EXIT
cd "$aqui/.." && "${PYTHON:-python3}" -m cantoria
