# Vídeos privados no Supabase

Siga as seções de banco e servidor do [guia da prévia](preview.md). Use um projeto dedicado. Revise as políticas existentes de Storage para que nenhuma regra mais ampla permita acesso ao acervo.

1. No Auth crie uma conta técnica confirmada com senha longa e exclusiva, sem convite, sem vínculo em studio_private.members e sem privilégios administrativos.
2. Execute [a configuração do armazenamento](../supabase/migrations/0002_storage.sql) substituindo o valor vazio pelo UUID dessa conta apenas no editor SQL. O espaço studio-videos é privado. A permissão permite incluir e ler, sem substituir ou apagar.
3. No servidor, configure STUDIO_BUCKET_LOGIN como objeto JSON com os campos email e password da conta técnica. Marque como sensível. Use a mesma origem HTTPS de SUPABASE_URL em STUDIO_MEDIA_ORIGIN. Nunca distribua a senha com o código ou o aplicativo.
4. Para disponibilizar o ZIP no painel, gere um arquivo do commit revisado com git archive -o studio/release.zip HEAD antes de enviar o pacote da implantação. Nunca inclua arquivos externos ao Git.
5. No notebook, salve um JSON privado contendo ORIGIN (painel), MEDIA_ORIGIN (projeto) e WORKER (mesmo segredo de STUDIO_WORKER). Inicie com python -m worker.notebook --pair CAMINHO. Para análise pela assinatura, consulte os requisitos no README antes de adicionar --assisted. O navegador pode ficar fechado.

## Funcionamento

O navegador envia diretamente ao armazenamento privado por URLs assinadas. O servidor lê as partes, verifica tamanho, cabeçalho e calcula o SHA-256 antes de registrar a versão. Cada original tem até 280 MiB. Após uma falha de envio, o painel confere a parte pelo SHA-256 e tenta enviá-la novamente até duas vezes se necessário. Acima de 4 MiB o painel junta as partes em memória ao abrir a versão. Um vídeo grande pode demorar para abrir. Os links de leitura duram dez minutos. Não compartilhe links assinados e mantenha os registros de rede privados.

O limite preventivo do acervo é 950 milhões de bytes, configurável em STUDIO_BUCKET_MAX_BYTES. Esse indicador soma versões concluídas. Transferências interrompidas e simultâneas podem consumir espaço adicional. Confira armazenamento e tráfego no provedor. Cada versão, download, verificação e reprodução consome recursos. Não há limpeza automática. Guarde os originais e confira os hashes antes de migrar.

O notebook precisa estar ligado e conectado somente durante o processamento. O navegador do editor precisa ficar aberto até o envio terminar. Os demais editores podem abrir o acervo, baixar arquivos, ajustar legendas e enfileirar edições independentemente. A agenda é simulada. O tamanho das partes faz parte do formato armazenado. Preserve esse valor ao atualizar uma instalação com acervo. A conta compartilhada registra tudo sob o mesmo nome e impede auditoria individual. Prefira credenciais exclusivas.
