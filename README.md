# Logística Reversa — primeira versão

Plataforma web em português para registrar devoluções por nota fiscal sem acesso ao XML.

## O que está incluído
- Leitor USB/Bluetooth que funciona como teclado: insere a chave de 44 dígitos no campo.
- Validação do dígito verificador e do modelo 55; número, série e CNPJ do **emitente** extraídos da chave.
- Upload/foto pelo celular do DANFE. A leitura de código em imagem usa zxing-cpp; o texto usa Tesseract em português, executado localmente.
- Sugestões de nome do **cliente/destinatário** e valor total, somente quando reconhecíveis. Quando não houver segurança, ficam vazias para digitação. A conferência humana é obrigatória.
- Registro de motivo, HUB, observações e foto; status e histórico; busca e exportação CSV.
- Banco SQLite persistente. Login por senha compartilhada e proteção dos formulários.

## Instalação (na máquina/servidor da empresa)
Requer Python 3.11 ou superior e Tesseract com idioma português. Em Debian/Ubuntu, instale `tesseract-ocr` e `tesseract-ocr-por` com o administrador de TI.

1. Extraia o pacote.
2. Crie um ambiente Python: `python -m venv .venv` e ative-o.
3. Instale: `pip install -r requirements.txt`.
4. Defina APP_SECRET (chave aleatória de pelo menos 32 caracteres) e APP_PASSWORD (senha forte de pelo menos 12 caracteres). O arquivo `.env.example` é uma referência, não é carregado automaticamente.
5. Execute `python app/main.py`. O serviço usa apenas 127.0.0.1:5000. Abra http://127.0.0.1:5000 no próprio computador.

Exemplo em Linux/macOS:
```bash
export APP_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export APP_PASSWORD='DefinaSuaSenhaForteAqui'
python app/main.py
```
Em Windows PowerShell, defina `$env:APP_SECRET` e `$env:APP_PASSWORD` antes de executar.

Para produção, a TI deve usar HTTPS e proxy reverso autenticado/limitado, com o aplicativo em 127.0.0.1. Exemplo de processo: `gunicorn --chdir app --bind 127.0.0.1:5000 main:app`. Defina COOKIE_SECURE=1 quando o acesso externo ocorrer por HTTPS. A câmera depende do navegador/dispositivo: a tela oferece upload com opção de fotografia; não há scanner contínuo em vídeo.

## Fluxo diário
1. Entre com a senha definida.
2. Nova devolução → clique no campo Chave e passe o leitor; clique Identificar.
3. Envie/fotografe o DANFE e clique Ler foto.
4. Confira número/série, nome do destinatário e **valor total da nota**. Corrija sugestões incorretas.
5. Selecione motivo, informe HUB/observações, marque a conferência e salve.
6. Abra o registro para atualizar o status e consultar histórico.

## Limitações importantes
- Sem XML ou integração fiscal, nome e valor NÃO vêm do código de barras. A foto/OCR é uma sugestão e não garante precisão.
- Esta versão aceita uma devolução por chave: não divide a mesma NF-e em várias coletas. Não tem itens, quantidades nem valor efetivo devolvido.
- O painel soma o valor das notas, não das mercadorias devolvidas. Totais incluem cancelados; pendências excluem concluídos/cancelados.
- A validação da chave verifica estrutura/dígito, não autorização, cancelamento ou situação fiscal na SEFAZ.
- Não emite nota fiscal de devolução. Não consulta SEFAZ, ERP ou TMS.
- Senha compartilhada: não identifica cada operador. Antes do uso por equipes, implemente contas individuais, perfis e auditoria por usuário.
- A TI deve adicionar limitação de tentativas de login, backups, retenção de fotos, controles de LGPD e testes de segurança antes de publicar.
- Dados ficam em `app/data` (ou DATA_DIR). Faça backup conjunto do banco e das imagens. Fotos ainda não vinculadas a um registro podem permanecer após abandono do formulário; estabeleça limpeza/retencão com a TI.

## Testes e validação
`python app/test_nfe.py` testa extração da chave, dígito inválido, conversão monetária e sugestões de OCR com texto sintético. Também foram executados testes de integração de login, proteção CSRF, renderização das telas, identificação da chave, cadastro, bloqueio de duplicidade, escape HTML, atualização de status, CSV e upload de imagem sintética. Os testes não comprovam leitura de DANFEs reais. O reconhecimento deve ser validado com notas de sua operação; não foi possível testar OCR com uma nota real neste pacote.

## Entrega
Código-fonte pronto para instalação e prévia visual da tela em HTML. A prévia não salva registros nem lê imagens. A aplicação não está hospedada e a instalação deve ser feita pela TI.
