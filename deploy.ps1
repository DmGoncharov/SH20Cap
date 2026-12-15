$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$remote = "kot@kot-dev-box.legionofdeath.ru"
# базу (data/cap.db) не возить: сервер единственный источник живых данных
ssh $remote "mkdir -p /home/kot/sh20cap/cap"
scp "$here\cap\*.py" "${remote}:/home/kot/sh20cap/cap/"
scp "$here\restart_cap.sh" "${remote}:/home/kot/sh20cap/"
ssh $remote "sed -i 's/\r$//' /home/kot/sh20cap/restart_cap.sh && bash /home/kot/sh20cap/restart_cap.sh"
