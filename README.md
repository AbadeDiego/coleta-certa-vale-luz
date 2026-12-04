# Coleta Certa — acompanhamento de Araripina

Sistema pronto para instalação em uma VPS Linux com Docker e Coolify. Não depende de serviços do ChatGPT, Supabase ou de um banco externo.

## O que está incluído

- Quatro ciclos do plano de 07/12/2026 a 15/01/2027, com 12 atividades principais e 50 entregas vinculáveis.
- Áreas separadas: Secretaria de Meio Ambiente, Secretaria de Infraestrutura e Coleta Certa.
- Nome informado do responsável, data da atividade, título, descrição, situação e cenário em cada registro.
- Até dez arquivos por registro, com limite inicial de 20 MB por arquivo.
- Fotos JPG/PNG/WEBP; relatórios PDF; documentos DOCX/PPTX/ODT; planilhas XLSX/ODS/CSV em UTF-8.
- Histórico preservado: correções são feitas com um novo registro; os anteriores continuam disponíveis.
- Relatório PDF com as atividades registradas e fotografias; CSV; ZIP com relatório, planilha, dados e originais das evidências.
- Filtros por ciclo, área, cenário e período; busca por texto e responsável; atualização automática do painel.
- Banco SQLite e anexos guardados no servidor, no mesmo volume persistente.
- Os cenários A (catadores) e B (limpeza urbana) permanecem em análise. Nenhum é assumido como executor.

As doze atividades correspondem às três frentes em cada ciclo. Cada registro pode ser vinculado a uma das entregas detalhadas da atividade ou à atividade como um todo. A situação da atividade é a situação informada na atualização mais recente, e não uma aprovação ou auditoria automática.

## Acesso sem login

Não há cadastro de usuário, senha ou autenticação. Qualquer pessoa com acesso ao endereço pode consultar e registrar atividades e baixar evidências. Os nomes são autodeclarados; a separação por Secretaria organiza os dados, mas não cria permissões de acesso. O painel não deve receber dados pessoais ou documentos que não possam ser compartilhados com quem tem o link.

O nome pode ser lembrado no próprio navegador para facilitar o próximo preenchimento. Os registros e anexos são armazenados no servidor, não no armazenamento do navegador.

## Instalar no Coolify

Consulte [INSTALACAO_COOLIFY.md](INSTALACAO_COOLIFY.md). O arquivo principal é `docker-compose.yml`; a aplicação escuta na porta interna **8000**. O serviço se chama `painel`; o volume `painel_data` é montado em `/app/data`.

O pacote não está publicado na VPS. É necessário colocar o código em um repositório acessível ao Coolify, configurar domínio e implantar. O Dockerfile e a configuração de armazenamento já estão incluídos.

## Teste local com Docker

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml up --build -d
```

Acesse `http://127.0.0.1:8000`. A porta fica restrita ao próprio servidor nessa configuração local. No Coolify, use somente o Compose principal e o proxy da plataforma.

## Executar sem Docker para desenvolvimento

Requer Python 3.12.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python scripts/dev.py --host 127.0.0.1 --port 8000
```

A aplicação cria `data/painel.sqlite3`, `data/uploads` e `data/exports`. `exports` contém apenas arquivos temporários de exportação, removidos após o download concluído. Os arquivos de upload e o banco permanecem em disco. Não remova o diretório `data` nem o volume persistente ao atualizar o código.

## Relatórios

Na aba **Relatórios**, selecione os filtros e baixe:

1. **PDF:** nome, área, atividade, entrega relacionada, data declarada, data e hora de recebimento, descrição e imagens anexadas. Documentos não fotográficos são relacionados; seus originais estão no ZIP.
2. **CSV:** os dados dos registros, com separador ponto e vírgula e codificação UTF-8 com BOM para Excel.
3. **ZIP:** PDF, CSV, `registros.json`, `manifesto-evidencias.json` e os arquivos originais organizados por ciclo, área e registro. O manifesto informa tamanho e SHA-256.

Os relatórios incluem apenas o que foi registrado, sem apresentar entregas planejadas como executadas. A data e hora de recebimento é gravada em UTC e exibida no horário de Brasília. A data da atividade é informada pelo responsável.

## Backup e restauração

Armazenamento persistente mantém os dados após recriar o contêiner; não substitui uma cópia de segurança.

No terminal do contêiner no Coolify:

```bash
python scripts/backup.py /tmp/backup-painel.zip
```

Copie o arquivo para um local externo à VPS. O script usa o mecanismo de cópia consistente do SQLite e inclui os originais referenciados pelo banco, verificando os hashes. Ele não sobrescreve um destino existente.

Para restaurar, pare a aplicação, preserve uma cópia do volume atual e extraia um backup verificado em `/app/data`: `painel.sqlite3` e a pasta `uploads`. Remova arquivos WAL/SHM remanescentes da instalação antiga somente depois de parar o serviço e preservar a cópia. Garanta que o usuário do contêiner (UID 10001) tenha acesso ao volume. Reinicie e confira os registros e anexos. Faça esse procedimento em uma cópia antes de usá-lo para recuperação real.

## Verificação realizada

- Sete testes automatizados cobrem persistência, filtros, anexos, exportações, histórico, envios simultâneos e validação de entradas.
- Envio de foto e PDF, consulta do histórico, ampliação da imagem e download de PDF/ZIP foram verificados no Chrome.
- Backup e leitura de uma cópia restaurada foram verificados com registros de teste.
- O pacote de instalação não contém o banco ou os registros usados nos testes.
- A imagem Docker não foi construída neste ambiente, que não dispõe de Docker. A instalação real no Coolify e o comportamento no domínio da VPS devem ser conferidos no primeiro deploy.
- Layout responsivo incluído. A verificação visual em navegador nesta entrega foi realizada em desktop.

Para repetir os testes:

```bash
pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

## Arquivos principais

| Arquivo | Finalidade |
|---|---|
| `app/plan.json` | Ciclos, áreas, atividades, datas e entregas do plano |
| `app/main.py` | API, SQLite, uploads e exportações |
| `app/reporting.py` | Relatório em PDF |
| `web/` | Interface, marcas e cópia do plano em PDF |
| `Dockerfile` | Imagem de produção, com usuário sem privilégios |
| `docker-compose.yml` | Serviço e volume persistente para Coolify |
| `scripts/backup.py` | Backup consistente do banco e evidências |
| `tests/test_app.py` | Testes de integração |

Não altere os identificadores das atividades de `app/plan.json` depois que existirem registros vinculados. Alterações do plano devem preservar os IDs existentes ou receber uma migração explícita. Use uma única instância/contêiner com o volume local nesta versão.
