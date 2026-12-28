# Cantoria

Karaokê para a sua casa. Pega a música do YouTube, acha a letra sincronizada, tira a voz e dá nota. Os convidados escolhem as músicas pelo celular antes da festa.

![O convite, a vez de cantar no celular e o palco](docs/telas.png)

| Onde | O que faz |
|---|---|
| **NAS (ZimaOS)** | Site, fila, busca no YouTube, letras e arquivos. Fica sempre ligado. |
| **PC** | Separa a voz, sincroniza a letra palavra por palavra e desenha a melodia para a nota. Só precisa estar ligado para preparar músicas. |
| **TV ou notebook** | Abre o palco no navegador. O microfone pode ser ligado nele ou ser o celular de quem canta. |

O PC é que chama o NAS: não precisa abrir porta nem ter endereço fixo. Com o PC desligado, a música toca com a voz original e sem nota.

## 1. Instalar no NAS

1. Copie esta pasta para o NAS, por exemplo em `/DATA/cantoria`.
2. Copie `.env.exemplo` com o nome `.env` e escolha a `CANTORIA_SENHA`. Ela protege a administração na internet: use uma boa.
3. No terminal do ZimaOS, dentro da pasta:

   ```bash
   docker compose up -d --build
   ```

4. Abra `http://IP-DO-NAS:8420` e entre em **Sou o anfitrião**.

## 2. Instalar no PC (Windows)

1. Copie a pasta `pc` para o computador.
2. Abra `instalar.bat`. Ele baixa um Python só para a Cantoria, sem mexer no do sistema.
3. Abra `iniciar.bat` e informe o endereço do NAS e a chave, que estão em **Ajustes** no site.
4. Na primeira música ele baixa os modelos (cerca de 1 GB).

Usa placa NVIDIA, AMD ou Intel, por DirectML. Para abrir junto com o Windows, rode `abrir-com-o-windows.bat`.

No Linux: `./instalar.sh` ou, com placa NVIDIA, `./instalar.sh nvidia`.

## 3. Abrir para fora de casa, sem VPN

Usa o Cloudflare Tunnel, que é grátis. Não abre portas no roteador e já vem com `https`. Precisa de um domínio seu na Cloudflare.

1. No painel da Cloudflare, abra **Zero Trust > Networks > Tunnels** e crie um túnel do tipo *Cloudflared*.
2. Copie a chave do túnel (o texto longo depois de `--token`) para `TUNNEL_TOKEN`, no arquivo `.env`.
3. Em **Public Hostname**, escolha o endereço (`karaoke.seudominio.com`) e aponte para `http://cantoria:8420`.
4. No NAS:

   ```bash
   docker compose --profile fora up -d
   ```

5. No site, em **Ajustes**, escreva o endereço público. Os convites e o QR code passam a usá-lo.

De fora, cada pessoa só enxerga o evento do convite dela e não consegue baixar as músicas. A administração pede a senha.

## Antes da festa

1. Crie o evento e mande o link pelo WhatsApp.
2. Deixe o PC ligado. Na página do evento dá para ver o que já está pronto.
3. Confira as músicas marcadas com **Conferir a letra** ou **Sem letra**, na aba **Músicas**. Dá para trocar a letra, colar outra ou acertar o atraso.

## Na hora

- **Com microfone:** ligue no computador da TV e abra o palco pelo endereço público. O navegador só libera microfone em `https://` ou em `localhost`.
- **Sem microfone:** quem canta usa o próprio celular, só para a nota. A voz não sai em nenhuma caixa, não é gravada e nem sai do aparelho: o celular manda apenas a altura das notas.
  - O botão **Usar celular como microfone** aparece na página do convite para quem está cantando e para a próxima pessoa. Nas músicas seguintes ele tende a ligar sozinho.
  - Precisa do endereço público (passo 3), mesmo dentro de casa, e da tela do celular aberta.
  - Para usar o celular mesmo com um microfone na TV, abra o microfone no palco e escolha **Celular de quem está cantando**.
- Teclas: espaço pausa, `N` próxima, setas para cima e para baixo mudam o tom, `V` liga a voz original, `I` o instrumental, `F` tela cheia.
- Quem está cantando também muda o tom e a voz original pelo celular.
- A nota compara a sua afinação com a do cantor original. A oitava não importa, e o atraso do microfone é descoberto sozinho.

## MVSep (opcional)

O [MVSep](https://mvsep.com) separa a voz nos computadores deles, com modelos melhores que os do PC. Vem desligado. Para ligar, rode `usar-mvsep.bat` e digite a chave ali mesmo.

- **A música sai da sua casa.** A Cantoria manda sem o título, não publica e pede para apagar assim que recebe o resultado.
- O MVSep [sofreu uma invasão em outubro de 2026](https://mvsep.com/security-incident), com cópia de contas, chaves e arquivos. Use uma senha exclusiva.
- Conta grátis processa uma música por vez. Se o serviço falhar, o PC separa.

Uma música de 4 minutos, com o que dá para saber hoje:

| | Voz separada, em dB (mais é melhor) | Tempo |
|---|---|---|
| **PC, processador** | 12,6 medidos aqui; 9,6 na régua do MVSep | 2 min 25 s medidos num Xeon de 4 núcleos a 2,3 GHz |
| **PC, placa de vídeo** | Igual ao processador, porque o modelo é o mesmo | Meça com `comparar.bat` |
| **MVSep, modelo padrão** | 12,2 na régua do MVSep | Meça com `comparar.bat`; depende da fila |

As duas réguas usam músicas diferentes. Só compare números da mesma régua: 9,6 com 12,2.

Para comparar processador, placa de vídeo e MVSep no seu computador, rode `comparar.bat`. Ele baixa quatro músicas de referência (980 MB), mede tempo e qualidade e abre um relatório com os áudios.

## Problemas comuns

| O que acontece | O que fazer |
|---|---|
| O YouTube pede para confirmar que não é um robô | Exporte os cookies de uma conta do YouTube para `cookies.txt` e coloque na pasta de dados do NAS. Prefira uma conta que não seja a sua principal. |
| O microfone não aparece, na TV ou no celular | Abra pelo endereço `https://`. No celular, toque no cadeado ao lado do endereço e libere o microfone. |
| A nota sobe sem ninguém cantar | No palco, abra o microfone e ligue **Cancelar a música que entra no microfone**. |
| A letra está adiantada ou atrasada | **Músicas** > a música > **Atrasar a letra**. |
| O PC aparece desligado | Abra `iniciar.bat` e veja a mensagem na janela. |

As músicas são para uso em casa, com os seus convidados. Baixar vídeos contraria os termos do YouTube, e apresentação pública pode exigir licença do ECAD.

## Créditos

Ideia e parte da inspiração visual: [KeyUp](https://github.com/owenliu0924/KeyUp). O código da Cantoria foi escrito do zero.
Letras: [LRCLIB](https://lrclib.net). Download: [yt-dlp](https://github.com/yt-dlp/yt-dlp). Mudança de tom: [Signalsmith Stretch](https://github.com/Signalsmith-Audio/signalsmith-stretch).
Modelos: Kim Vocal 2 (separação), Omnilingual ASR (sincronia), Whisper turbo (transcrição) e SwiftF0 (melodia).

## Testes

```bash
cd servidor && pytest            # servidor
cd pc && pytest                  # programa do PC
cd web && pnpm check && pnpm test
```

`servidor/tests/ensaio.sh` sobe tudo com YouTube e letras de mentira. Com ele no ar, os roteiros em `web/ensaio` usam a Cantoria num navegador de verdade: `telas` passeia pelas telas, `nota` e `celular` conferem a nota, `atrito` testa toque duplo, internet caindo, microfone negado e páginas recarregadas, e `regras` confere contraste, alvos de toque e saltos em todas as telas, no celular e no computador, nos temas claro e escuro.
