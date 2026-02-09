@echo off
REM Example runner. Edit query/out/limit as needed.
REM Provider can be: ddg (no key) or bing (needs BING_API_KEY env var)

set PROVIDER=ddg
set QUERY=golden retriever
set OUT=D:\ml\data\images
set LIMIT=250
set SAFESEARCH=Moderate
set TYPE=jpg
set MINW=512
set MINH=512

python -m downloader.cli download --provider %PROVIDER% --query "%QUERY%" --out "%OUT%" --limit %LIMIT% --safesearch %SAFESEARCH% --type %TYPE% --min-width %MINW% --min-height %MINH%
