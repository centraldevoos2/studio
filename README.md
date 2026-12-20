# Studio

Painel de edição de vídeos com processamento no computador da equipe. Esta prévia permite enviar um original, gerar cortes, revisar versões, salvar legendas e simular aprovações. Cada instalação atende uma equipe. O código não inclui contas, identidades de marca, vozes, acervo ou publicador.

## Guias de instalação e operação

- [Usar sua GPU, testar NVIDIA e Intel, trocar de computador ou voltar à CPU](docs/gpu.md)
- [Configurar o login, guardar as chaves e separar o código dos dados privados](docs/acesso.md)
- [Configurar a hospedagem e o banco](docs/preview.md)
- [Receber vídeos de outros computadores](docs/storage.md)

- [Integrar um catálogo e um publicador existentes](docs/catalogo.md)

## Acesso remoto

Para usar a nuvem privada sem abrir uma porta no computador, siga o [guia do Supabase Storage](docs/storage.md). O painel recebe pedidos mesmo quando o notebook está desligado. O processamento retoma quando o editor local volta a executar.

## Teste no Windows

Use Python 3.12 ou mais recente, FFmpeg e ffprobe no PATH. Dentro do repositório, execute no PowerShell.

```powershell
py -m venv ../studio-env
$python = "../studio-env/Scripts/python.exe"
& $python -m pip install -r requirements.txt -r worker/requirements.txt
& $python -m studio.local add teste admin
& $python -m studio.local add montagem editor
& $python -m studio.local serve
```

Defina senhas exclusivas com pelo menos 12 caracteres. Em um segundo terminal na mesma pasta, inicie o editor.

```powershell
& ../studio-env/Scripts/python.exe -m worker.notebook
```

Abra [o painel local](http://127.0.0.1:5941), envie um MP4, abra **Ajustes**, selecione a velocidade e clique em **Gerar nova versão**. Compare com o original, salve a legenda e simule uma data futura. A agenda local usa o horário de Brasília. No modo independente, nenhum processo lê a agenda para publicar.

O administrador pode consultar o histórico. Editores têm acesso a todas as ferramentas de edição. Arquivos, banco SQLite e segredos locais ficam em `~/.studio-local`. Proteja essa pasta e mantenha o FFmpeg atualizado.

## Editor e consumo

- Corte, enquadramento, título em duas linhas, volume geral e velocidade usam FFmpeg e Pillow. A fonte pode ser definida em `STUDIO_FONT`.
- Texto livre e sugestões aguardam o modo `--assisted`. Ele exige Codex CLI autenticado localmente com ChatGPT. O editor envia oito quadros, título, legenda e contexto recente para análise. A análise não ouve a voz. Revise as permissões de uso do material e da assinatura antes de ativar.
- O editor aguarda se a leitura da franquia falhar, se detectar créditos avulsos ou se alguma janela alcançar 90%. A verificação depende da versão do CLI. Mantenha cobrança adicional desativada na conta. Não há alternativa de API paga no código.
- Criação a partir de roteiro, troca de voz, mixagem por faixa e publicação em redes sociais dependem de integrações privadas ainda não conectadas.
- A fila retoma falhas transitórias após 2, 10, 30 e depois 120 minutos. Arquivo incompatível ou ajuste impossível pede revisão. Não remova a pasta de trabalho durante tentativas.

## Testes

Com o ambiente acima, Node.js e Google Chrome instalados, use o mesmo terminal que definiu $python.

```powershell
& $python -m pip install pytest ruff playwright
& $python -m ruff check .
& $python -m compileall -q studio worker app.py
node --check public/main.js
& $python -m pytest -q
```

O teste de navegador usa perfil temporário, servidor local e clipe sintético. É ignorado se Playwright não estiver instalado. Os testes não chamam o modelo nem redes sociais.

Veja [a configuração da prévia remota](docs/preview.md). O código deste Studio está sob a [licença MIT](LICENSE). Não inclui contas, vídeos, arquivos de clientes ou credenciais de serviços externos.

## Usar de outros computadores

O [modo de mídia compartilhada](docs/remote.md) separa o servidor de arquivos, o painel e o processo de edição. Os editores precisam somente de um navegador com acesso ao painel. A edição e a assinatura continuam no computador vinculado. Clonar o código não concede acesso a nenhuma instalação existente.
