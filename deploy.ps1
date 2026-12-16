$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$remote = "kot@kot-dev-box.legionofdeath.ru"
# базу (data/cap.db) не возить: сервер единственный источник живых данных
ssh $remote "mkdir -p /home/kot/sh20cap/cap/static /home/kot/sh20cap/cap/locale/ru/LC_MESSAGES /home/kot/sh20cap/scripts"
scp "$here\cap\*.py" "${remote}:/home/kot/sh20cap/cap/"
scp "$here\cap\locale\ru\LC_MESSAGES\*.po" "${remote}:/home/kot/sh20cap/cap/locale/ru/LC_MESSAGES/"
scp "$here\cap\static\*" "${remote}:/home/kot/sh20cap/cap/static/"
scp "$here\scripts\*.py" "${remote}:/home/kot/sh20cap/scripts/"
scp "$here\restart_cap.sh" "$here\restart_cap_root.sh" "${remote}:/home/kot/sh20cap/"
ssh $remote "sed -i 's/\r$//' /home/kot/sh20cap/restart_cap.sh /home/kot/sh20cap/restart_cap_root.sh && bash /home/kot/sh20cap/restart_cap.sh"

