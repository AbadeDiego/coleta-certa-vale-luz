# Instalação na VPS Hostinger com Coolify

## Configuração pronta

| Campo | Valor |
|---|---|
| Método | Aplicação a partir de repositório Git |
| Estratégia de construção | Docker Compose |
| Diretório base | `/` se os arquivos estiverem na raiz do repositório |
| Arquivo Compose | `/docker-compose.yml` |
| Serviço HTTP | `painel` |
| Porta interna | `8000` |
| Verificação de saúde | `/health` |
| Volume | `painel_data` |
| Destino persistente | `/app/data` |
| Réplicas | Uma |

## Passos

1. Extraia o ZIP. Coloque **o conteúdo da pasta `coleta-certa-painel`** em um repositório Git ao qual seu Coolify tenha acesso. O `Dockerfile`, `requirements.txt` e `docker-compose.yml` devem ficar na raiz desse repositório. Não envie `.env`, `data`, backups ou arquivos de teste pessoais.
2. No projeto e ambiente desejados do Coolify, crie uma aplicação usando esse repositório.
3. Selecione a estratégia **Docker Compose**. Informe o diretório base e o arquivo da tabela acima. Se usar uma subpasta no repositório, escolha essa subpasta como diretório base.
4. Confira o serviço `painel` e o volume que aponta para `/app/data`. O banco e os uploads precisam compartilhar esse armazenamento persistente.
5. Configure o domínio do serviço com a porta interna. Exemplo de preenchimento no Coolify: `https://projeto.seudominio.com.br:8000`. O acesso do usuário será pelo HTTPS normal; o sufixo indica a porta do contêiner para o proxy. Substitua pelo seu domínio real e aponte o DNS para a VPS.
6. Em variáveis de ambiente, mantenha `MAX_UPLOAD_MB=20`. Se configurar `PUBLIC_ORIGIN`, use a URL pública exata, como `https://projeto.seudominio.com.br`, sem `:8000` e sem barra final. Não é uma senha nem um controle de acesso.
7. Implante e aguarde a verificação de saúde. O serviço cria o banco e as pastas na primeira execução.
8. Confira o sistema em uma janela normal e outra anônima ou outro computador. Registre uma atividade de teste, com nome, data e um anexo; confira se o outro navegador vê o mesmo registro e se os relatórios são baixados corretamente.
9. Reinicie/reimplante **preservando o volume**. Confirme que o registro e o anexo continuam disponíveis. Use um registro identificado como teste, pois esta versão preserva o histórico e não tem botão de exclusão.
10. Agende a rotina de backup conforme o README e guarde uma cópia fora da VPS.

As telas e os rótulos podem variar conforme a versão do Coolify. O Compose principal não publica uma porta diretamente no host: o domínio passa pelo proxy do Coolify. Não use `docker-compose.local.yml` nesse recurso.

## Atualizações

Atualize o código e reimplante o mesmo recurso, mantendo o nome do serviço e o volume. Não remova ou renomeie o volume, não use `docker compose down -v` e não substitua o banco existente pelo banco de um ambiente de teste.

## Acesso

O sistema foi feito sem login por solicitação do projeto. Quem acessar o endereço poderá consultar registros e evidências e enviar novos registros. As áreas organizam as atividades, mas não verificam se o usuário pertence à Secretaria escolhida.

## Referências oficiais

- [Docker Compose no Coolify](https://coolify.io/docs/applications/builds/docker-compose)
- [Armazenamento persistente no Coolify](https://coolify.io/docs/applications/configuration/persistent-storage)

O pacote está preparado para instalação; nenhum servidor, domínio, credencial ou conta Hostinger/Coolify foi acessado para publicar esta entrega.
