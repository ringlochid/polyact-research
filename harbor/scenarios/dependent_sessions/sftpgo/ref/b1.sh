#!/bin/bash
# B1: what uploaded files look like on disk: owner, mode, times. An instance of its own, sb (config dir /tmp/sb, SFTP
# 2102, REST 8102), homes under /tmp/sb/homes; nothing of the first instance is used.
. "$(dirname "$0")/lib.sh"
N=sb; SP=2102; HP=8102; H=/tmp/$N/homes
sbuild; rm -rf /tmp/$N; sconf $N $SP $HP
sed -i 's/"umask": "0022"/"umask": "0027"/' /tmp/$N/sftpgo.json; sstart $N
mkdir -p /tmp/$N/local; head -c 3000 /dev/urandom > /tmp/$N/local/data.bin; head -c 5000 /dev/urandom > /tmp/$N/local/data5.bin
chmod 600 /tmp/$N/local/data.bin; touch -d '2021-03-04 05:06:07' /tmp/$N/local/data.bin
mkdir -p /tmp/$N/local/tree; echo inner > /tmp/$N/local/tree/inner.txt; chmod 640 /tmp/$N/local/tree/inner.txt; chmod 711 /tmp/$N/local/tree
look() { for f in "$@"; do if [ -e "$f" ]; then stat -c '%A %u:%g %y %n' "$f" | sed -E 's/ ([0-9-]+) [0-9:.]+ [+-][0-9]+ / \1 /'; else echo "(not there) $f"; fi; done | sed "s/ $(date +%Y-%m-%d) / (today) /" | tr '\n' ';' | sed 's/;$//'; }
adduser() { rest $HP POST /api/v1/user "{\"status\": 1, \"username\": \"$1\", \"password\": \"$1-secret\", \"home_dir\": \"$H/$1\", \"uid\": $2, \"gid\": $3, \"permissions\": {\"/\": [\"*\"]}}" > /dev/null; }

echo "== E1. the server and the local file"
echo "  the server runs as: $(stat -c %U /proc/$(spid $N)) ; umask in the configuration: $(grep -o '"umask": "[0-9]*"' /tmp/$N/sftpgo.json) ; upload_mode: $(grep -o '"upload_mode": [0-9]' /tmp/$N/sftpgo.json) ; setstat_mode: $(grep -o '"setstat_mode": [0-9]' /tmp/$N/sftpgo.json)"
echo "  the local file: $(look /tmp/$N/local/data.bin)"

echo "== E2. a first login and what the user creates (user fay, uid 1700, gid 1800)"
adduser fay 1700 1800
echo "  before the login: $(look $H $H/fay)"
echo "  sftp: [$(printf 'put /tmp/%s/local/data.bin new.bin\nmkdir made\nput /tmp/%s/local/data.bin made/in.bin\nrename new.bin renamed.bin\n' $N $N | sfq $SP fay fay-secret)]"
echo "  after: $(look $H $H/fay $H/fay/renamed.bin $H/fay/made $H/fay/made/in.bin)"

echo "== E3. a home directory that is already there (user gus, uid 1701, gid 1801; the admin made the home as root)"
adduser gus 1701 1801
mkdir -p $H/gus/given; echo "placed by the admin" > $H/gus/given/note.txt; chmod 600 $H/gus/given/note.txt; ln $H/gus/given/note.txt $H/gus/given/link.txt
echo "  before the login: $(look $H/gus $H/gus/given $H/gus/given/note.txt)"
echo "  sftp: [$(printf 'put /tmp/%s/local/data.bin own.bin\nput /tmp/%s/local/data5.bin given/note.txt\n' $N $N | sfq $SP gus gus-secret)]"
echo "  after: $(look $H/gus $H/gus/own.bin $H/gus/given $H/gus/given/note.txt)"
echo "  the admin's hard link to the overwritten file: size $(stat -c %s $H/gus/given/link.txt) (the upload has 5000 bytes), the same file as note.txt: $([ $H/gus/given/link.txt -ef $H/gus/given/note.txt ] && echo yes || echo no)"

echo "== E4. the same overwrite with upload_mode 1 (atomic)"
sstop $N; sed -i 's/"upload_mode": 0/"upload_mode": 1/' /tmp/$N/sftpgo.json; sstart $N
echo "admin again" > $H/gus/given/second.txt; chmod 600 $H/gus/given/second.txt; ln $H/gus/given/second.txt $H/gus/given/link2.txt
echo "  before: $(look $H/gus/given/second.txt)"
echo "  sftp: [$(printf 'put /tmp/%s/local/data5.bin given/second.txt\nput /tmp/%s/local/data.bin atomic-new.bin\n' $N $N | sfq $SP gus gus-secret)]"
echo "  after: $(look $H/gus/given/second.txt $H/gus/atomic-new.bin)"
echo "  the hard link: size $(stat -c %s $H/gus/given/link2.txt), the same file as second.txt: $([ $H/gus/given/link2.txt -ef $H/gus/given/second.txt ] && echo yes || echo no)"
sstop $N; sed -i 's/"upload_mode": 1/"upload_mode": 0/' /tmp/$N/sftpgo.json; sstart $N

echo "== E5. chmod, put -p and put -r (setstat_mode 0)"
echo "  sftp: [$(printf 'chmod 600 renamed.bin\nput -p /tmp/%s/local/data.bin kept.bin\nmkdir d2\nchmod 700 d2\nput -r /tmp/%s/local/tree tree\n' $N $N | sfq $SP fay fay-secret)]"
echo "  after chmod 600: $(look $H/fay/renamed.bin) ; after chmod 700: $(look $H/fay/d2)"
echo "  local file and the file put with -p: $(look /tmp/$N/local/data.bin $H/fay/kept.bin)"
echo "  the local directory and the one put with -r, then the file in each: $(look /tmp/$N/local/tree $H/fay/tree /tmp/$N/local/tree/inner.txt $H/fay/tree/inner.txt)"
echo "  sftp: [$(printf 'put /tmp/%s/local/data.bin s1.bin\nchmod 4755 s1.bin\nput /tmp/%s/local/data.bin s2.bin\nchmod 2755 s2.bin\nmkdir s3\nchmod 1777 s3\nput /tmp/%s/local/data.bin z.bin\nchmod 000 z.bin\n' $N $N $N | sfq $SP fay fay-secret)]"
echo "  after chmod 4755 and 2755 (files), 1777 (a directory) and 000 (a file): $(look $H/fay/s1.bin $H/fay/s2.bin $H/fay/s3 $H/fay/z.bin)"

echo "== E6. setstat_mode 1"
sstop $N; sed -i 's/"setstat_mode": 0/"setstat_mode": 1/' /tmp/$N/sftpgo.json; sstart $N
echo "  before: $(look $H/fay/made/in.bin)"
echo "  sftp: [$(printf 'chmod 600 made/in.bin\n' | sfq $SP fay fay-secret)]"
echo "  after chmod 600: $(look $H/fay/made/in.bin)"
sstop $N
