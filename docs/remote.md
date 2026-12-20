# Mídia compartilhada e edição no notebook

O navegador envia o arquivo por HTTPS ao serviço de mídia. O painel confere o recibo e registra o pedido no Postgres. O notebook busca o pedido, baixa o original, compara o SHA-256, edita e devolve a nova versão. O navegador pode reproduzir por partes, avançar no vídeo e baixar o resultado sem conexão direta com o notebook. Quando o editor está desligado, novos pedidos aguardam na fila.

## Servidor de arquivos

O exemplo usa Linux, systemd, Python 3.10 ou superior e um domínio com HTTPS. Use um diretório separado para esta instalação. Não coloque os arquivos sob a raiz pública do site.

1. Copie studio/__init__.py e studio/storage.py para /opt/studio-media/current/studio/. Crie o ambiente em /opt/studio-media/venv e instale ops/requirements.txt nesse ambiente.
2. Crie /etc/studio-media.env, somente para o administrador do servidor, com STUDIO_ORIGIN (URL HTTPS do painel sem barra final) e STUDIO_MEDIA_SECRET (segredo aleatório exclusivo, pelo menos 40 caracteres, igual ao do painel). Não copie a senha do banco, o token do editor ou credenciais do Codex para o serviço.
3. Instale ops/studio-media.service em /etc/systemd/system/, confira o caminho e defina limites adequados ao disco. O exemplo usa um processo, quatro threads, teto de 4 GB e reserva de 10 GiB livres. O limite conta arquivos em transferência. Não exclui arquivos para liberar espaço. Monitore o consumo, as cópias de segurança e eventuais envios interrompidos antes da confirmação do recibo.
4. Adicione o trecho ops/media.caddy ao bloco HTTPS do domínio de mídia, antes do proxy geral. Configure no servidor um limite de corpo de pelo menos 290 MiB nesse caminho. Desabilite logs de URLs assinadas e cache público para esse caminho. Valide a configuração e teste com um arquivo sintético.
5. Defina STUDIO_MEDIA_ORIGIN no painel e MEDIA_ORIGIN em pair.json com a mesma URL, por exemplo https://media.example.org/studio-media/v1. No notebook execute python -m worker.notebook --pair ../privado/pair.json --assisted. Use apenas um processo de edição por instalação, sem --local-media. Nenhuma porta do notebook precisa ficar pública.
6. Ao trocar de local, faça cópia dos arquivos já registrados, preservando nome e bytes. Confira cada hash e suspenda novos uploads durante a troca. Guarde as cópias anteriores até validar o retorno.

Os links assinados de leitura valem dez minutos. Quando expirarem, reabra o vídeo para obter outro. Trate os links como privados. A autenticação do painel não deve ser compartilhada com pessoas sem autorização. Prefira uma senha forte.

## Distribuição da versão

Para disponibilizar o código no botão do painel, execute na raiz do checkout revisado antes da publicação:

~~~sh
git archive --format=zip --output=studio/release.zip HEAD
~~~

Revise todo arquivo rastreado antes de criar o pacote. Nunca inclua chaves, mídia, dados pessoais ou configurações reais. O download requer uma sessão válida e oferece somente o conteúdo da revisão empacotada, sem a pasta .git. Para alterar uma instalação, edite um clone próprio, teste e publique com as suas próprias credenciais. A agenda desta versão é de simulação.
