# Acesso, chaves e configuração privada

O repositório contém a lógica, os nomes das variáveis, as migrações, a interface e o editor local. Não inclui chaves reais. Baixar o código cria uma instalação independente. Acesso à instalação de outra equipe exige autorização dessa equipe.

| Informação | Onde configurar | Quem precisa |
|---|---|---|
| Login e senha do painel | Cadastro local ou Supabase Auth e vínculo de membro no banco | Pessoa que entra no painel |
| STUDIO_ORIGIN e STUDIO_MEDIA_ORIGIN | Ambiente do servidor e cópias sem o prefixo STUDIO_ no vínculo | Servidor e editor |
| STUDIO_WORKER | Ambiente privado do servidor e campo WORKER do vínculo | Apenas servidor e computador de edição |
| STUDIO_MEDIA_SECRET | Variável privada do servidor, também no serviço de arquivos se for autogerenciado | Servidor |
| STUDIO_BUCKET_LOGIN | JSON com email e password da conta técnica restrita ao armazenamento | Servidor |
| SUPABASE_URL e SUPABASE_PUBLISHABLE_KEY | Ambiente do servidor | Autenticação no projeto escolhido |
| STUDIO_DATABASE_URL | Variável sensível com a conexão do usuário de banco restrito | Servidor |
| STUDIO_PROFILES | JSON com identificadores e nomes de exibição | Servidor |
| STUDIO_SHARED_ACCESS | Opcional. Objeto com uid de membro ativo, user e hash scrypt do Werkzeug | Servidor |
| Autenticação do Codex | Login local pelo aplicativo oficial no computador de edição | Operador desse computador |

## Instalação sem chaves externas

No [modo local](../README.md) o primeiro cadastro cria a configuração e o SQLite em ~/.studio-local. Use uma senha exclusiva. Não é preciso contratar hospedagem nem fornecer chave de IA para cortar, reenquadrar, mudar a velocidade ou aplicar uma headline manual.

## Configuração remota

1. Use um projeto novo, configure o [banco e o servidor](preview.md) e escolha o [armazenamento privado](storage.md).
2. Gere valores diferentes para STUDIO_WORKER e STUDIO_MEDIA_SECRET com um gerenciador de senhas. Use pelo menos 40 caracteres aleatórios por valor. Marque os segredos como sensíveis na hospedagem. Não cole valores reais em chats, commits, exemplos, tickets ou capturas de tela.
3. Na máquina de edição, salve o arquivo abaixo **fora do repositório** em uma pasta privada. Substitua os três exemplos. WORKER é o mesmo segredo de STUDIO_WORKER. Este arquivo dá acesso à fila e às mídias dos pedidos.

~~~json
{
  "ORIGIN": "https://painel.example.org",
  "MEDIA_ORIGIN": "https://projeto.example.org",
  "WORKER": "SUBSTITUIR_POR_SEGREDO_EXCLUSIVO"
}
~~~

4. Rode o editor com --pair apontando para esse arquivo. O navegador dos editores precisa apenas do login do painel. Não entregue o arquivo de vínculo, o acesso ao banco ou os tokens da conta de IA a quem só precisa editar pelo site.
5. Teste a saída da sessão e a recusa de acesso anônimo. Links temporários de mídia já emitidos podem continuar válidos até expirar. Não os compartilhe.
6. Prefira contas individuais. Com um login compartilhado, o histórico registra todos com o mesmo nome. Se precisar revogar sessões, invalide-as no banco além de trocar a senha.

## Antes de publicar uma cópia

Revise git status, git diff --cached e o histórico do repositório. A lista de arquivos permitidos em .gitignore reduz inclusões acidentais, mas não detecta segredos dentro de código. Gere o ZIP somente com git archive de uma revisão conferida. Se um segredo vazar, revogue e substitua na origem, atualize os consumidores e revise os registros de uso. Apagar a linha do código não invalida um segredo.

Não há chaves escondidas que liberem postagem real, vozes de terceiros ou acervo de produção. A agenda da versão independente simula a aprovação. O código não publica em redes sociais.
