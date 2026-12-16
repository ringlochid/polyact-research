# The environment the application runs with in the lab: the image's test settings (/build.sh), with mail really
# sent to the next server. Source it; then `python email_handler.py`, `python cron.py -j <job>` and so on.
service postgresql status > /dev/null 2>&1 || service postgresql start > /dev/null 2>&1
redis-cli ping > /dev/null 2>&1 || service redis-server start > /dev/null 2>&1
for _ in $(seq 1 60); do su postgres -c "psql -d test -Atc 'select 1'" > /dev/null 2>&1 && break; sleep 0.5; done
. /app/venv/bin/activate
cd /app
export PYTHONPATH=/app PYTHONUNBUFFERED=1
export URL=http://localhost:7777 LOCAL_FILE_UPLOAD=1
export EMAIL_DOMAIN=sl.local SUPPORT_EMAIL=support@sl.local ADMIN_EMAIL=admin@sl.local
export EMAIL_SERVERS_WITH_PRIORITY='[(10, "mx1.sl.local.")]'
# The image's local_data/dkim.key is in PKCS#8 form, which dkimpy cannot read (every forward then fails with
# 'Cannot create DKIM signature' and a 421): use a copy in the traditional RSA form.
mkdir -p /tmp/lab
[ -s /tmp/lab/dkim.key ] || openssl rsa -in /app/local_data/dkim.key -traditional -out /tmp/lab/dkim.key 2> /dev/null
export DKIM_PRIVATE_KEY_PATH=/tmp/lab/dkim.key
export DB_URI=postgresql://test:test@localhost:5432/test
export FLASK_SECRET=secret
export BUCKET=to_fill AWS_ACCESS_KEY_ID=to_fill AWS_SECRET_ACCESS_KEY=to_fill
export PADDLE_VENDOR_ID=1 PADDLE_MONTHLY_PRODUCT_ID=2 PADDLE_YEARLY_PRODUCT_ID=3
export PADDLE_PUBLIC_KEY_PATH=local_data/paddle.key.pub
export OPENID_PRIVATE_KEY_PATH=local_data/jwtRS256.key OPENID_PUBLIC_KEY_PATH=local_data/jwtRS256.key.pub
export WORDS_FILE_PATH=local_data/test_words.txt
export GITHUB_CLIENT_ID=to_fill GITHUB_CLIENT_SECRET=to_fill GOOGLE_CLIENT_ID=to_fill GOOGLE_CLIENT_SECRET=to_fill
export FACEBOOK_CLIENT_ID=to_fill FACEBOOK_CLIENT_SECRET=to_fill
export PGP_SENDER_PRIVATE_KEY_PATH=local_data/private-pgp.asc
export ALLOWED_REDIRECT_DOMAINS='[]'
export POSTMASTER=postmaster@sl.local NOREPLY=noreply@sl.local
export RECOVERY_CODE_HMAC_SECRET=1234567890123456789
export MEM_STORE_URI=redis://localhost
export DISABLE_ONBOARDING=1
export EVENT_WEBHOOK_DISABLE=1
# The next server (Postfix in production): the stand-in lab/sink.py
export POSTFIX_SERVER=127.0.0.1 POSTFIX_PORT=2525
export NAMESERVERS=127.0.0.1
mkdir -p /tmp/lab
