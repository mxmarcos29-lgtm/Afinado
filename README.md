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

Tudo pela tela do ZimaOS, sem terminal.

1. Abra [nas/cantoria.yml](https://raw.githubusercontent.com/mxmarcos29-lgtm/afinado/main/nas/cantoria.yml) e salve o arquivo no computador (`Ctrl+S`, tipo "Todos os arquivos").
2. No painel do ZimaOS, toque em **+** e em **Install a customized app**.
3. Toque em **Import**, no canto de cima, e na aba **Docker Compose**. Escolha o arquivo `cantoria.yml` (ou cole o texto dele, se a sua versão deixar) e toque em **Install**. Não use o `docker-compose.yml` da pasta do projeto: ele é só para o terminal.
4. Abra `http://IP-DO-NAS:8420` e crie a senha do anfitrião. Ela protege a administração na internet: use uma boa.
5. Espere a preparação, que leva alguns minutos na primeira vez. A página abre sozinha quando terminar.

Para atualizar, reinicie o app. As músicas ficam em `AppData/cantoria`, dentro de **ZimaOS-HD**.

<details>
<summary>Instalar pelo terminal</summary>

1. No GitHub, abra **Code > Download ZIP** e extraia. No app de arquivos do ZimaOS, copie a pasta para **ZimaOS-HD** com o nome `cantoria`. No terminal, esse lugar se chama `/DATA`.
2. No ZimaOS, abra **Settings > Developer Mode** e ligue o terminal (**Web-based Terminal** ou **SSH Access**).
3. No terminal, entre na pasta:

   ```bash
   cd /DATA/cantoria
   ```

4. Escolha a senha do anfitrião, com 8 letras ou mais. Use só letras, números e hífen. Ela protege a administração na internet: use uma boa.

   ```bash
   echo 'CANTORIA_SENHA=troque-esta-senha' > .env
   ```

5. Ligue. A primeira vez demora alguns minutos. Se aparecer "permission denied", ponha `sudo` na frente.

   ```bash
   docker compose up -d --build
   ```


Para atualizar, troque os arquivos da pasta, sem apagar o `.env`, e repita o passo 5. As músicas ficam em `/DATA/AppData/cantoria`.

</details>

## 2. Instalar no PC (Windows)

![A janela da Cantoria no PC](docs/pc.png)

1. No PC, abra o site da Cantoria, entre em **Ajustes** e toque em **Baixar programa do Windows**.
2. Extraia o ZIP e abra `Cantoria.bat`. Se o Windows avisar que protegeu o computador, toque em **Mais informações > Executar assim mesmo**.
3. Espere a instalação. A janela abre sozinha, já conectada ao NAS, e baixa os modelos (cerca de 1 GB).

Ao fechar a janela, ela continua na bandeja, ao lado do relógio, e abre junto com o Windows. O ícone tem uma bolinha verde trabalhando, cinza em pausa e vermelha com problema. Para sair de vez, clique nele com o botão direito e escolha **Sair**.

Quando o NAS se atualiza, o programa do PC se atualiza com ele. Fica tudo em `%LOCALAPPDATA%\Cantoria`: para remover, saia da Cantoria e apague essa pasta e os atalhos **Cantoria PC**.

Usa placa NVIDIA, AMD ou Intel, por DirectML. No Linux, sem janela: `./instalar.sh` ou, com placa NVIDIA, `./instalar.sh nvidia`.

## 3. Abrir para fora de casa, sem VPN

Usa o Cloudflare Tunnel, que é grátis. Não abre portas no roteador e já vem com `https`, sem o qual o microfone não funciona.

**Para testar, sem domínio nem conta**

1. Instale do mesmo jeito o texto de [nas/tunel.yml](https://raw.githubusercontent.com/mxmarcos29-lgtm/afinado/main/nas/tunel.yml).
2. Nas configurações desse app, abra **Terminal and Logs** e procure o endereço `https://...trycloudflare.com`.
3. No site, em **Ajustes**, escreva esse endereço em **Endereço público**. Ele muda quando o app reinicia.

**Para usar sempre, com um domínio seu na Cloudflare**

1. No painel da Cloudflare, abra **Networking > Tunnels**, crie um túnel e copie a chave (o texto longo depois de `--token`). No Zero Trust, o caminho é **Networks > Connectors**.
2. No texto de `nas/tunel.yml`, troque a linha `command` por esta, com a sua chave, e instale:

   ```yaml
   command: tunnel --no-autoupdate run --token COLE-A-CHAVE-AQUI
   ```

3. No túnel, adicione uma rota **Published application**: escolha o endereço (`karaoke.seudominio.com`) e, em **Service URL**, escreva `http://localhost:8420`.
4. No site, em **Ajustes**, escreva o endereço público. Os convites e o QR code passam a usá-lo.

Quem instalou pelo terminal também pode usar `docker compose --profile fora up -d`, com `TUNNEL_TOKEN` no `.env` e `http://cantoria:8420` em **Service URL**.

De fora, cada pessoa só enxerga o evento do convite dela e não consegue baixar as músicas. A administração pede a senha.

## 4. Testar

Um passo de cada vez: se um falhar, resolva antes de seguir.

1. **NAS:** `http://IP-DO-NAS:8420` abre a Cantoria e aceita a senha.
2. **YouTube:** crie um evento, toque em **Pedir música**, busque uma música e peça. A porcentagem do download aparece na fila.
3. **PC:** em **Ajustes**, o PC aparece com a placa de vídeo e sem "Desligado". A música passa pela separação e fica pronta.
4. **Palco:** toque em **Abrir palco** e em **Cantar agora**. A voz some, a letra acompanha e as teclas `V` e setas mudam a voz e o tom.
5. **Convidado:** abra o QR code no celular, com os dados móveis e fora do Wi-Fi, e peça uma música.
6. **Nota:** cante com o microfone na TV e depois com **Usar celular como microfone**. Fique calado numa música: a nota tem que ficar perto de zero.

Os passos 5 e 6 precisam do endereço `https` da parte 3.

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
- No fim, a nota sobe e desce por uns 6 segundos antes de parar. Com pressa, aperte `N`: ela para na hora. Nos celulares, só aparece depois disso.

## MVSep (opcional)

O [MVSep](https://mvsep.com) separa a voz nos computadores deles, com modelos melhores que os do PC. Vem desligado. Para ligar, abra **Ajustes** na janela do PC, ligue **Usar o MVSep** e cole a chave.

- **A música sai da sua casa.** A Cantoria manda sem o título, não publica e pede para apagar assim que recebe o resultado.
- O MVSep [sofreu uma invasão em outubro de 2026](https://mvsep.com/security-incident), com cópia de contas, chaves e arquivos. Use uma senha exclusiva.
- Conta grátis: uma música por vez, até 10 minutos cada e 50 por dia. Se o serviço falhar, o PC separa.

Uma música de 4 minutos, com o que dá para saber hoje:

| | Voz separada, em dB (mais é melhor) | Tempo |
|---|---|---|
| **PC, processador** | 12,6 medidos aqui; 9,6 na régua do MVSep | 2 min 25 s medidos num Xeon de 4 núcleos a 2,3 GHz |
| **PC, placa de vídeo** | Igual ao processador, porque o modelo é o mesmo | Meça com `comparar.bat` |
| **MVSep, modelo padrão** | 12,2 na régua do MVSep | Meça com `comparar.bat`; depende da fila |

As duas réguas usam músicas diferentes. Só compare números da mesma régua: 9,6 com 12,2.

Para comparar processador, placa de vídeo e MVSep no seu computador, rode `comparar.bat`, em `%LOCALAPPDATA%\Cantoria`. Ele baixa quatro músicas de referência (980 MB), mede tempo e qualidade e abre um relatório com os áudios.

## Problemas comuns

| O que acontece | O que fazer |
|---|---|
| O YouTube pede para confirmar que não é um robô | Exporte os cookies de uma conta do YouTube para `cookies.txt` e coloque na pasta de dados do NAS. Prefira uma conta que não seja a sua principal. |
| O microfone não aparece, na TV ou no celular | Abra pelo endereço `https://`. No celular, toque no cadeado ao lado do endereço e libere o microfone. |
| A nota sobe sem ninguém cantar | No palco, abra o microfone e ligue **Cancelar a música que entra no microfone**. |
| A letra está adiantada ou atrasada | **Músicas** > a música > **Atrasar a letra**. |
| O NAS não abre | Nas configurações do app no ZimaOS, abra **Terminal and Logs** e leia o final. |
| O PC aparece desligado | Abra o atalho **Cantoria PC** e veja a mensagem na tela inicial. Em **Registro** dá para copiar os detalhes. |

As músicas são para uso em casa, com os seus convidados. Baixar vídeos contraria os termos do YouTube, e apresentação pública pode exigir licença do ECAD.

## Créditos

Ideia e parte da inspiração visual: [KeyUp](https://github.com/owenliu0924/KeyUp). O código da Cantoria foi escrito do zero.
Letras: [LRCLIB](https://lrclib.net). Download: [yt-dlp](https://github.com/yt-dlp/yt-dlp). Mudança de tom: [Signalsmith Stretch](https://github.com/Signalsmith-Audio/signalsmith-stretch).
Modelos: Kim Vocal 2 (separação), Omnilingual ASR (sincronia), Whisper turbo (transcrição) e SwiftF0 (melodia).

## Testes automáticos

```bash
cd servidor && pytest            # servidor
cd pc && pytest                  # programa do PC
cd web && pnpm check && pnpm test
```

`web/dist` vai junto no repositório, porque o NAS baixa o site pronto. Rode `pnpm build` antes de enviar uma mudança na interface.

Os testes da janela usam um NAS de mentira e não precisam de tela.

`servidor/tests/ensaio.sh` sobe tudo com YouTube e letras de mentira. Com ele no ar, os roteiros em `web/ensaio` usam a Cantoria num navegador de verdade: `telas` passeia pelas telas, `nota` e `celular` conferem a nota, `atrito` testa toque duplo, internet caindo, microfone negado e páginas recarregadas, e `regras` confere contraste, alvos de toque e saltos em todas as telas, no celular e no computador, nos temas claro e escuro.
