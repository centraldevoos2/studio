# Usar a GPU do seu computador

O painel recebe o vídeo, guarda o pedido e exibe o resultado. O programa local, chamado de editor ou worker, baixa o material e executa o FFmpeg no computador vinculado. A opção de GPU acelera a codificação H.264 do resultado. A análise pelo Codex, os filtros, a legenda e o áudio seguem o fluxo normal. Ativar a GPU não torna o modelo de IA local.

## 1. Preparar o computador

Siga a [instalação do README](../README.md). Abra o PowerShell na pasta do repositório. Se escolheu outro nome para o ambiente Python, ajuste o primeiro caminho.

~~~powershell
$python = "../studio-env/Scripts/python.exe"
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion
ffmpeg -version
ffprobe -version
& $python -m worker.encoder
~~~

O diagnóstico gera meio segundo de imagem sintética por opção e descarta a saída. Não usa rede, acervo nem franquia de IA. Verifique **OK** na opção escolhida. A presença do nome na lista de codecs sozinha não garante compatibilidade com a placa e o driver.

| Opção | Codificador | Uso |
|---|---|---|
| cpu | libx264 | Padrão, inclusive em máquinas sem GPU compatível |
| nvidia | h264_nvenc | NVIDIA com NVENC disponível |
| intel | h264_qsv | Intel com Quick Sync disponível |

## 2. Selecionar o dispositivo

Aguarde o fim do pedido atual. Encerre apenas o editor da instalação que deseja trocar. Se iniciou no terminal, use Ctrl+C. Mantenha o painel e o banco em execução. Defina uma única opção no terminal que vai iniciar o editor.

~~~powershell
$env:STUDIO_ENCODER = "nvidia"
~~~

Para Intel, use "intel". Para voltar ao padrão, use "cpu". A seleção vale só para processos iniciados a partir desse terminal. Para manter a preferência, coloque a definição no script privado de inicialização do editor, antes de executar o Python. Não grave caminhos do computador no Git.

Se a versão do driver não aceitar o NVENC exigido pelo FFmpeg instalado, use a CPU, uma Intel que tenha passado no teste ou uma instalação confiável de FFmpeg compatível. Para testar outro executável local sem mudar o sistema, ajuste o exemplo e rode o diagnóstico novamente.

~~~powershell
$env:STUDIO_GPU_FFMPEG = "D:\Ferramentas\ffmpeg\bin\ffmpeg.exe"
& $python -m worker.encoder
~~~

FFmpeg e ffprobe do PATH continuam necessários. O executável opcional só é utilizado na codificação com GPU. Para desfazer a escolha do caminho, use Remove-Item Env:STUDIO_GPU_FFMPEG -ErrorAction SilentlyContinue.

## 3. Iniciar o editor

Para um painel que roda só nesta máquina, mantenha o servidor local do README aberto e execute no segundo terminal.

~~~powershell
& $python -m worker.notebook
~~~

Para o painel remoto, use apenas o comando abaixo, com o [vínculo privado da instalação](storage.md). Substitua o caminho pelo seu.

~~~powershell
& $python -m worker.notebook --pair "D:\Privado\pair.json"
~~~

Adicione --assisted apenas para usar a conta do Codex já autenticada localmente. Para as edições em Ajustes, não é necessário login no Codex. Abra um MP4 curto com áudio no painel, aplique 1,2× em Ajustes, gere uma versão e confira início, fim, voz e imagem antes de aprovar.

## 4. Conferir o que realmente rodou

~~~powershell
Get-ChildItem "$HOME\.studio-local\edits" -Recurse -Filter worker.log |
  Select-String "Encoder local|Repetindo com CPU" |
  Select-Object -Last 8
~~~

O registro informa qual codificador concluiu a tarefa. Em caso de falha do codificador de GPU, o editor tenta novamente com CPU dentro do mesmo pedido. Continuam valendo os testes de duração e sincronismo. Falta de espaço e erro de origem precisam de correção específica. Hardware e software podem gerar tamanhos e níveis de compressão diferentes. Compare a qualidade visual e o tempo com o mesmo trecho.

## 5. Mudar de notebook ou usar um servidor com GPU

1. Aguarde a fila ficar livre, pare o editor antigo e desative a inicialização automática dele. A trava de execução local não abrange outros computadores.
2. Instale o mesmo código e dependências no destino. Rode o diagnóstico nesse computador. Não mova cookies, a sessão do ChatGPT nem a pasta de credenciais de outra pessoa.
3. No modo remoto mantenha o mesmo painel, banco e armazenamento. Configure o arquivo de vínculo fora do Git e restrinja o acesso ao usuário responsável. Se o computador antigo deixar de ser confiável, troque STUDIO_WORKER no servidor e no vínculo e publique a configuração antes de religar.
4. Autentique o Codex no destino somente se necessário. Inicie uma instância do editor e confirme o status no painel. Produza apenas um teste com um arquivo descartável. Para voltar, pare o novo editor antes de religar o anterior.
5. O modo totalmente local usa SQLite e arquivos locais. Nesse modo é necessário copiar também o diretório privado completo com servidor e editor parados. Preserve uma cópia de recuperação e verifique o conteúdo antes de remover a instalação antiga.

Um servidor alugado pode gerar custos. Este projeto não provisiona recursos de nuvem automaticamente.
