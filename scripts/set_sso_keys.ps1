# One-time: puts the keys of the cap-shop EVE application on the server (the secret is typed hidden and never shown).
$remote = "kot@kot-dev-box.legionofdeath.ru"
$clientId = "f621e0a965d949e29a3642bb5d60ef83"
$callback = "https://xixbuild.legionofdeath.ru/sso/callback"
$secure = Read-Host "Secret Key of the EVE application (typing is hidden)" -AsSecureString
$secret = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
if (-not $secret -or $secret.Length -lt 20) { throw "The secret is empty or too short: nothing was written" }
$text = "EVE_SSO_COOP_CLIENT_ID=$clientId`nEVE_SSO_COOP_CLIENT_SECRET=$secret`nEVE_SSO_COOP_CALLBACK_URL=$callback`n"
$text | ssh $remote "umask 077; mkdir -p /home/kot/sh20cap_data && cat > /home/kot/sh20cap_data/sso.env && sed -i -e '1s/^\xef\xbb\xbf//' -e 's/\r$//' /home/kot/sh20cap_data/sso.env && chmod 600 /home/kot/sh20cap_data/sso.env && echo written: && ls -l /home/kot/sh20cap_data/sso.env"
