# Baixar XML de NF-e

Aplicativo desktop para ler chaves de acesso em uma planilha Excel, validar as chaves e baixar XML de NF-e pelo Portal Danfe.

![Janela do aplicativo](Janela.png)

## Baixar aplicativo

[Baixar BaixarXML.exe — versão 1.0.0](https://github.com/abnerdevbr/baixar-xml-nfe/releases/download/1.0.0/BaixarXML.exe)

## Requisitos

- Windows e Python 3.11 ou superior
- Dependências definidas em `requirements.txt`
- Para planilhas antigas `.xls`, instale também `xlrd`

## Instalação e execução

No PowerShell, na pasta do projeto:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Para ler arquivos `.xls`, execute `.\.venv\Scripts\python.exe -m pip install xlrd`.

Escolha a planilha e a aba, informe a coluna das chaves e o nome da empresa, selecione ENTRADA ou SAIDA e inicie. O destino padrão é a Área de Trabalho, com o formato `NFE XML - ENTRADA - EMPRESA` ou `NFE XML - SAIDA - EMPRESA`. Arquivos XML já existentes e não vazios não são baixados novamente. O relatório CSV é salvo na pasta de destino.

O nome da pasta usa o formato acima e o intervalo padrão entre consultas é 1,5 segundo. Notas antigas são consultadas por padrão; marque a opção correspondente para ignorar chaves com mais de três meses.

## Certificados

O aplicativo valida certificados HTTPS usando os certificados padrão do `requests`. Se um antivírus ou proxy interceptar a conexão, marque **Usar certificados do Windows** para usar a cadeia de certificados do sistema.

## Limites e erros

O serviço gratuito limita pedidos por IP e a consulta de notas recentes. O programa pausa entre consultas, respeita respostas `Retry-After`, repete erros temporários e interrompe quando a API indica limite diário por IP ou problema de autenticação/plano. Chaves numéricas do Excel são recusadas porque o Excel pode ter alterado sua precisão; formate a coluna como Texto e cole as chaves novamente.

Consulte [a documentação do Portal Danfe](https://portaldanfe.com/api-danfe) para os limites vigentes. A chave de API é opcional. Se **Lembrar** for marcado, ela é guardada nas configurações de usuário do Windows; caso contrário, não é persistida.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Empacotamento

Instale PyInstaller no ambiente e execute a partir da pasta do projeto:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\pyinstaller.exe --onefile --windowed --name BaixarXML --icon icon.ico --add-data "icon.ico;." main.py
```

O executável será criado em `dist\BaixarXML.exe`.
