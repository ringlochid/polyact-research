#!/bin/sh
# Pre-consume script of the office: the accounting program writes its text reports in Windows-1252 and paperless
# wants UTF-8. A text file that is not valid UTF-8 is converted in place.
case "$1" in
*.txt | *.TXT)
	if ! iconv -f UTF-8 -t UTF-8 "$1" > /dev/null 2>&1; then
		iconv -f WINDOWS-1252 -t UTF-8 "$1" > "$1.tmp" && mv "$1.tmp" "$1"
	fi
	;;
esac
