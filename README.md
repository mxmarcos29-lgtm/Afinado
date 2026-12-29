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
3. Espere a instalação. A janela abre sozinha, já conectada ao NAS, e baixa os modelos (cerca de 1,3 GB).

Ao fechar a janela, ela continua na bandeja, ao lado do relógio, e abre junto com o Windows. O ícone tem uma bolinha verde trabalhando, cinza em pausa e vermelha com problema. Para sair de vez, clique nele com o botão direito e escolha **Sair**.

Quando o NAS se atualiza, o programa do PC se atualiza com ele. Fica tudo em `%LOCALAPPDATA%\Cantoria`: para remover, saia da Cantoria e apague essa pasta e os atalhos **Cantoria PC**.

Usa placa NVIDIA, AMD ou Intel, por DirectML. No Linux, sem janela: `./instalar.sh` ou, com placa NVIDIA, `./instalar.sh nvidia`.

## 3. Abrir para fora de casa, sem VPN

Não abre portas no roteador e já vem com `https`, sem o qual o microfone não funciona. Há três jeitos: escolha um.

Antes de abrir, confira se a senha do anfitrião é boa. É ela que protege a administração na internet.

### Para testar hoje, sem conta e sem gastar

O endereço muda toda vez que o NAS ou o túnel reinicia. Serve para experimentar, não para a festa.

1. Abra [nas/tunel.yml](https://raw.githubusercontent.com/mxmarcos29-lgtm/afinado/main/nas/tunel.yml) e salve no computador (`Ctrl+S`, tipo "Todos os arquivos").
2. No ZimaOS, instale como fez com a Cantoria: **+ > Install a customized app > Import > Docker Compose**, escolha o arquivo e toque em **Install**.
3. Nas configurações do app **Túnel da Cantoria**, abra **Terminal and Logs** e procure o endereço `https://...trycloudflare.com`.
4. Na Cantoria, em **Ajustes > Acesso de fora de casa**, cole esse endereço em **Endereço público**.
5. Desligue o Wi-Fi do celular e abra o endereço com os dados móveis. Se a Cantoria aparecer, funcionou.

### Para usar sempre, grátis e sem domínio

Usa o Tailscale Funnel. O endereço é fixo, como `https://cantoria.tail12ab.ts.net`. Só o NAS entra no Tailscale: os convidados abrem o endereço no navegador e não instalam nada.

1. **Conta:** crie uma em [login.tailscale.com](https://login.tailscale.com/start), no plano grátis.
2. **Arquivo:** salve [nas/tailscale.yml](https://raw.githubusercontent.com/mxmarcos29-lgtm/afinado/main/nas/tailscale.yml) no computador e instale no ZimaOS, como fez com a Cantoria.
3. **Entrar:** nas configurações do app **Cantoria fora de casa**, abra **Terminal and Logs**. Vai aparecer um link que começa com `https://login.tailscale.com`. Abra e entre na sua conta.
4. **Liberar:** volte ao registro. Se aparecer outro link, abra e aceite ligar o Funnel e o HTTPS.
5. **Endereço:** quando o registro disser **Pronto**, copie o endereço que termina em `.ts.net`.
6. **Cantoria:** em **Ajustes > Acesso de fora de casa**, cole em **Endereço público**.
7. **Não deixar vencer:** no painel do Tailscale, em **Machines**, abra o menu **⋯** da `cantoria` e toque em **Disable key expiry**. Sem isso, o acesso para depois de alguns meses.
8. **Teste:** com o Wi-Fi do celular desligado, abra o endereço. Na primeira vez, ele pode levar alguns minutos para funcionar.

O Tailscale limita a velocidade do Funnel e não diz quanto. Para pedir músicas e usar o celular como microfone, o volume é pequeno. Para o palco fora de casa, use o programa do notebook, que baixa as músicas antes.

### Para usar sempre, com um domínio seu

Usa o Cloudflare Tunnel. O túnel é grátis, mas o domínio, como `seudominio.com`, se paga por ano.

1. **Conta:** crie uma em [dash.cloudflare.com](https://dash.cloudflare.com/sign-up).
2. **Domínio:** compre um no próprio painel da Cloudflare. Se você já tem um em outro lugar, como o Registro.br, adicione-o no painel e troque os servidores DNS dele pelos dois que a Cloudflare mostrar. A troca pode levar algumas horas.
3. **Túnel:** no painel, abra **Networking > Tunnels** e toque em **Create Tunnel**. Dê o nome `cantoria` e toque em **Create Tunnel** de novo.
4. **Chave:** em **Setup Environment**, escolha **Docker**. No comando que aparece, copie só o texto longo depois de `--token`. Essa chave é secreta.
5. **Arquivo:** salve [nas/tunel-fixo.yml](https://raw.githubusercontent.com/mxmarcos29-lgtm/afinado/main/nas/tunel-fixo.yml) no computador, abra no Bloco de Notas, troque `COLE-A-CHAVE-AQUI` pela chave e salve.
6. **NAS:** se você fez o teste acima, desinstale antes o app **Túnel da Cantoria**. Depois instale o arquivo do passo 5 do mesmo jeito. No painel da Cloudflare, o túnel passa a aparecer como **Healthy**.
7. **Endereço:** abra o túnel no painel. Em **Routes**, toque em **Add route** e em **Published application**. Em **Hostname**, escreva `karaoke` e escolha o seu domínio. Em **Service URL**, escreva `http://localhost:8420`. Toque em **Add route**.
8. **Cantoria:** em **Ajustes > Acesso de fora de casa**, escreva `https://karaoke.seudominio.com` em **Endereço público**. Os convites e o QR code passam a usar esse endereço.
9. **Teste:** com o Wi-Fi do celular desligado, abra o endereço e entre num evento.

Para fechar o acesso de fora, pare o app **Túnel da Cantoria** ou **Cantoria fora de casa** no ZimaOS. Dentro de casa, tudo continua funcionando.

Quem instalou pelo terminal também pode usar `docker compose --profile fora up -d`, com `TUNNEL_TOKEN` no `.env` e `http://cantoria:8420` em **Service URL**.

De fora, cada pessoa só enxerga o evento do convite dela e não consegue baixar as músicas. A administração pede a senha.

## Levar para outra casa, com um notebook

O programa do notebook só cuida do palco: não prepara músicas nem precisa de placa de vídeo. Ele acha o NAS sozinho, pela rede de casa ou pelo endereço público, e libera o microfone. O notebook não precisa do Tailscale.

1. **Endereço público:** faça a parte 3 e confira se ele está em **Ajustes**, no site.
2. **Instalar, ainda em casa:** no notebook, abra o site, entre em **Ajustes** e toque em **Baixar programa do notebook**. Extraia o ZIP inteiro e abra o **Cantoria.bat**.
3. **Baixar as músicas, ainda em casa:** no programa, clique em **Abrir Cantoria**, entre com a senha do anfitrião, abra o palco do evento e toque em **Baixar músicas**. Espere aparecer que elas estão neste computador. Use sempre o mesmo navegador: as músicas ficam guardadas nele.
4. **Na festa:** ligue o notebook na internet e na TV e abra o palco pelo programa.

A internet ainda é usada para a fila, os pedidos, a letra e as músicas novas. Enquanto uma música toca, a próxima da fila já vai baixando. Se a internet cair, a música que está tocando continua, mas a próxima só começa quando ela voltar. Para liberar espaço depois, abra **Microfone e ajustes do palco** e toque em **Apagar músicas baixadas**.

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

- **Com microfone:** ligue-o no computador da TV. O navegador só libera o microfone no próprio computador ou em `https://`, nunca em `http://IP-DO-NAS`. Por isso:
  - Se a TV está ligada no PC que tem o programa da Cantoria, abra o site pelo botão **Abrir Cantoria** do programa. Na primeira vez, entre com a senha do anfitrião.
  - Em outro computador, abra o palco pelo endereço público (parte 3).
- **Sem microfone:** quem canta usa o próprio celular, só para a nota. A voz não sai em nenhuma caixa, não é gravada e nem sai do aparelho: o celular manda apenas a altura das notas.
  - O botão **Usar celular como microfone** aparece na página do convite para quem está cantando e para a próxima pessoa. Nas músicas seguintes ele tende a ligar sozinho.
  - Precisa do endereço público (passo 3), mesmo dentro de casa, e da tela do celular aberta.
  - Para usar o celular mesmo com um microfone na TV, abra o microfone no palco e escolha **Celular de quem está cantando**.
- Teclas: espaço pausa, `N` próxima, setas para cima e para baixo mudam o tom, `V` liga a voz original, `I` o instrumental, `F` tela cheia.
- Quem está cantando também muda o tom e a voz original pelo celular.
- A nota compara a sua afinação com a do cantor original. A oitava não importa, e o atraso do microfone é descoberto sozinho.
- Quem canta mais ou menos fica perto de 85, e quem desafina com vontade, perto de 70. Para deixar mais fácil ou mais difícil, abra o microfone no palco e mude a **Exigência da nota**.
- A nota é um número inteiro, de 0 a 100, e só aparece no fim. Quem faz 90 ou mais às vezes é sorteado e leva 100: quanto mais perto, maior a chance.
- No fim, a nota sobe e desce por uns 6 segundos antes de parar. Com pressa, aperte `N`: ela para na hora. Nos celulares, só aparece depois disso.

## MVSep (opcional)

O [MVSep](https://mvsep.com) separa a voz nos computadores deles, com modelos melhores que os do PC. Vem desligado. Para ligar, abra **Ajustes** na janela do PC, ligue **Usar o MVSep** e cole a chave.

- **A música sai da sua casa.** A Cantoria manda sem o título, não publica e pede para apagar assim que recebe o resultado.
- O MVSep [sofreu uma invasão em outubro de 2026](https://mvsep.com/security-incident), com cópia de contas, chaves e arquivos. Use uma senha exclusiva.
- Conta grátis: uma música por vez, até 10 minutos cada e 50 por dia. Se o serviço falhar, o PC separa.

## Qualidade da separação no PC

Em **Ajustes**, na janela do PC, a opção **Caprichar no instrumental** vem ligada. Ela usa um modelo mais novo, que leva menos pedaços dos instrumentos junto com a voz. Medido aqui em trechos de quatro músicas de estúdio:

| | Instrumental, em dB (mais é melhor) | Uma música de 4 minutos, só no processador |
|---|---|---|
| **Caprichado** (Mel-Band RoFormer) | 15,9 | 13 min 30 s |
| **Rápido** (Kim Vocal 2) | 14,8 | 2 min 25 s |

Os tempos são de um Xeon de 4 núcleos a 2,3 GHz. Com placa de vídeo é bem mais rápido. Antes de usar a placa, a Cantoria confere se ela dá o mesmo resultado que o processador; se não der, avisa no **Registro** e usa o processador.

Se ainda faltar corpo no instrumental, suba um pouco o controle **Voz** no palco: ele devolve o que saiu junto com a voz.

Para comparar processador, placa de vídeo e MVSep no seu computador, rode `comparar.bat`, em `%LOCALAPPDATA%\Cantoria`. Ele baixa quatro músicas de referência (980 MB), mede tempo e qualidade e abre um relatório com os áudios.

## Problemas comuns

| O que acontece | O que fazer |
|---|---|
| O YouTube pede para confirmar que não é um robô | Exporte os cookies de uma conta do YouTube para `cookies.txt` e coloque na pasta de dados do NAS. Prefira uma conta que não seja a sua principal. |
| O microfone não aparece, na TV ou no celular | No PC, abra pelo botão **Abrir Cantoria** do programa. Em outro aparelho, abra pelo endereço `https://`. No celular, toque no cadeado ao lado do endereço e libere o microfone. |
| A nota sobe sem ninguém cantar | No palco, abra o microfone e ligue **Cancelar a música que entra no microfone**. |
| A letra está adiantada ou atrasada | **Músicas** > a música > **Atrasar a letra**. |
| O NAS não abre | Nas configurações do app no ZimaOS, abra **Terminal and Logs** e leia o final. |
| O PC aparece desligado | Abra o atalho **Cantoria PC** e veja a mensagem na tela inicial. Em **Registro** dá para copiar os detalhes. |

As músicas são para uso em casa, com os seus convidados. Baixar vídeos contraria os termos do YouTube, e apresentação pública pode exigir licença do ECAD.

## Créditos

Ideia e parte da inspiração visual: [KeyUp](https://github.com/owenliu0924/KeyUp). O código da Cantoria foi escrito do zero.
Letras: [LRCLIB](https://lrclib.net). Download: [yt-dlp](https://github.com/yt-dlp/yt-dlp). Mudança de tom: [Signalsmith Stretch](https://github.com/Signalsmith-Audio/signalsmith-stretch).
Modelos: [Mel-Band RoFormer](https://huggingface.co/phuongnse/mel-roformer-kim-onnx) da Kimberley Jensen e Kim Vocal 2 (separação), Omnilingual ASR (sincronia), Whisper turbo (transcrição) e SwiftF0 (melodia).

## Testes automáticos

```bash
cd servidor && pytest            # servidor
cd pc && pytest                  # programa do PC
cd web && pnpm check && pnpm test
```

`web/dist` vai junto no repositório, porque o NAS baixa o site pronto. Rode `pnpm build` antes de enviar uma mudança na interface.

Os testes da janela usam um NAS de mentira e não precisam de tela.

`servidor/tests/ensaio.sh` sobe tudo com YouTube e letras de mentira. Com ele no ar, os roteiros em `web/ensaio` usam a Cantoria num navegador de verdade: `telas` passeia pelas telas, `nota` e `celular` conferem a nota, `atrito` testa toque duplo, internet caindo, microfone negado e páginas recarregadas, e `regras` confere contraste, alvos de toque e saltos em todas as telas, no celular e no computador, nos temas claro e escuro.
