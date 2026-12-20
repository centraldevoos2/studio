# Conectar um catálogo existente

Por padrão, o Studio independente simula o calendário. A conexão opcional exige um servidor próprio que implemente o contrato descrito em studio/official.py. Não inclui credenciais nem autorização para publicar. Mantenha uma única fila de postagem e um único registro de entregas.

O servidor do painel lê STUDIO_CATALOG como JSON privado com origin (endereço HTTPS sem barra final), key (segredo aleatório exclusivo com pelo menos 48 caracteres) e, se necessário, approval (hash scrypt do Werkzeug para a confirmação de aprovação). Não use a senha de acesso do painel como chave técnica. Configure STUDIO_PROFILES com os mesmos identificadores que existem no catálogo. Dados de teste com outros perfis ficam separados em Envios. Cada instalação deve usar servidores e chaves próprios.

O painel autentica consultas do lado do servidor com X-Studio-Link e gera autorizações temporárias de leitura e download. O catálogo responde por state, admin/activity, view, job, retry, caption, import-version e approve. Os endereços de arquivos devem ser acessíveis ao navegador por HTTPS. O catálogo valida o perfil, o identificador de revisão, a disponibilidade da data e a versão conferida antes de qualquer aprovação. As rotas de controle da máquina e de postagem não ficam acessíveis pela integração.

- **Envios** recebe originais privados. Abra um vídeo e use Ajustes ou Editor IA. O notebook processa os pedidos quando está conectado.
- **Preparar** copia apenas a versão escolhida para revisão no catálogo. O vídeo permanece sem data até a aprovação. Se a conexão cair, atualize a biblioteca antes de repetir.
- **Criar vídeo** envia o tema ao motor do catálogo. Confira o perfil selecionado e a franquia de voz antes de solicitar.
- **Aprovar e agendar** libera o publicador da instalação conectada. Revise o vídeo, o destino, a legenda e o horário de Brasília. Uma publicação sinalizada para verificação requer conferência no provedor antes de qualquer novo envio.
- **Histórico** permite alternar entre as ações do painel e os eventos do acervo.

A instalação independente inclui o cliente de integração de código aberto. Os componentes privados que detêm contas sociais, licenças de produção e automações externas continuam nos servidores de cada operador.
