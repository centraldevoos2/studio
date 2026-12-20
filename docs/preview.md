# Prévia remota

Cada equipe deve usar projeto, banco, diretório de mídia e segredos próprios. Não conecte a prévia a agendadores em operação.

## Banco e login

Aplique [a migração inicial](../supabase/migrations/0001_studio.sql) uma única vez em um projeto Supabase vazio. Ela cria um esquema privado, sete tabelas e a função de banco `studio_runtime` sem login. Nunca exponha esse esquema na API pública.

Crie um login dedicado PostgreSQL sem privilégios administrativos e conceda apenas `studio_runtime`. O aplicativo seleciona essa função por transação. Guarde a senha no gerenciador de segredos do ambiente. Use o pooler da região com TLS. Desabilite o cadastro público. Para cada conta confirmada no Auth, inclua uma linha ativa em `studio_private.members`, com o UUID em `uid`, nome de exibição único em `login` e `role` igual a editor ou admin. Deixe local_hash vazio. A sessão dura uma hora. Para revogar um acesso, desative a linha e invalide as sessões.

## Servidor

A [Vercel](https://vercel.com/docs/frameworks/backend/flask) utiliza app.py e public/. Configure apenas no servidor, com valores separados por ambiente.

| Variável | Valor |
|---|---|
| STUDIO_ORIGIN | Origem HTTPS do painel sem barra final |
| SUPABASE_URL | URL HTTPS do projeto |
| SUPABASE_PUBLISHABLE_KEY | Chave publicável do projeto para autenticação |
| STUDIO_DATABASE_URL | Conexão do usuário de serviço com senha codificada para URI |
| STUDIO_PROFILES | Mapa JSON como `{"demo":"Exemplo"}` |
| STUDIO_WORKER | Segredo exclusivo do notebook com pelo menos 40 caracteres aleatórios |
| STUDIO_MEDIA_ORIGIN | Origem HTTPS do servidor de arquivos |
| STUDIO_MEDIA_SECRET | Outro segredo aleatório de pelo menos 40 caracteres |

Confira plano, custos e proteção de acesso antes de ativar uma URL externa. Não exponha o computador por uma porta pública.

## Arquivos

A aplicação assina autorizações de leitura de dez minutos e escrita de trinta minutos. O navegador e o notebook transferem diretamente para um serviço de mídia. Em máquina separada, configure `STUDIO_MEDIA_ROOT` como diretório absoluto, privado e vazio. Repita STUDIO_ORIGIN e STUDIO_MEDIA_SECRET do painel. Atrás de proxy HTTPS, execute o servidor local de arquivos com as dependências de requirements.txt.

```sh
waitress-serve --listen=127.0.0.1:5942 --call studio.storage:storage_app
```

Use um sistema de arquivos com suporte a links físicos. Configure limites de espaço e evite registrar URLs assinadas. O cliente aceita MP4/MOV com cabeçalho ftyp até 280 MiB. Transferências interrompidas reiniciam o arquivo. Faça backups e confira sobras antes de excluir qualquer arquivo.

No notebook, use `python -m worker.notebook --pair CAMINHO`. O arquivo JSON privado, fora do Git, leva apenas ORIGIN, MEDIA_ORIGIN e WORKER com os valores correspondentes. O notebook inicia as conexões. Adicione --assisted apenas com autorização para usar a assinatura local. Nunca copie sessões do ChatGPT.

## Antes da transição

1. Teste login por função, expiração, auditoria, envio, edição e download. Simule desconexão e aprovações concorrentes.
2. Valide o motor privado e os limites de custo. Bloqueie geração de voz com resultado incerto.
3. Ensaie migração sobre cópias. Confira identificadores, versões, hashes, calendário, cancelamentos, recibos e pedidos em aberto.
4. Mantenha as simulações fora do publicador. Só uma origem poderá publicar. Nunca repita automaticamente um envio de resultado incerto.
5. Antes da troca, ensaie restauração e reconcilie todas as mudanças desde o backup.

## Prévia pessoal neste computador

A única exceção ao HTTPS para mídia é `http://127.0.0.1:5942`. Use este valor apenas na instalação pessoal de uma pessoa em um único computador. O navegador e o editor precisam rodar na mesma máquina. Quando solicitado pelo navegador, permita apenas a esta página o acesso local. Não publique essa porta na rede. Para usar de outra máquina, configure o servidor de mídia HTTPS separado.

## Conta compartilhada opcional

Para operar com um único login, use a variável sensível STUDIO_SHARED_ACCESS apenas no servidor. Informe um objeto JSON com os campos uid (identificador de um único membro ativo), user (apelido em minúsculas) e hash (resultado de werkzeug.security.generate_password_hash com scrypt). Use senha exclusiva. Nunca envie senhas ou configurações do ambiente para o Git. O modo compartilhado substitui no painel o login individual. O vínculo, a sessão e a atividade continuam no banco. A autoria será a mesma para todos. Alterar o hash invalida as sessões dessa conta. O modo individual fica disponível para outras instalações que omitirem a variável.

O editor consulta a franquia imediatamente antes de cada análise. Ao ler 90% ou mais em qualquer janela não inicia outra chamada. Uma análise iniciada abaixo desse patamar ainda pode ultrapassá-lo. O modelo local padrão é gpt-6.1-terra, configurável por STUDIO_MODEL. A assinatura só é verificada no notebook.

## Iniciar a mídia local junto com o editor

Com o ambiente Python configurado, use um diretório privado fora do repositório para dois arquivos JSON.

- pair.json contém ORIGIN, MEDIA_ORIGIN e WORKER.
- media.json contém STUDIO_ORIGIN, STUDIO_MEDIA_ROOT (pasta absoluta já existente, exclusiva de vídeos) e STUDIO_MEDIA_SECRET. O valor de STUDIO_ORIGIN deve ser igual a ORIGIN, sem barra final.

Execute no computador que guarda os vídeos, substituindo os caminhos abaixo.

~~~powershell
python -m worker.notebook --pair ../privado/pair.json --local-media ../privado/media.json --assisted
~~~

Este comando inicia os dois componentes em um único processo. A sessão do Codex fica no computador. Omita --assisted para usar apenas os ajustes locais.
