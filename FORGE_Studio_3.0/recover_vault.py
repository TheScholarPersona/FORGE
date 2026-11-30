#!/usr/bin/env python3
"""Read the password without echo and pass it to the local Node.js recovery utility."""
import getpass, pathlib, shutil, subprocess, sys
if len(sys.argv)!=3:sys.exit('Aufruf: python3 recover_vault.py <Tresor.json> <neuer Zielordner>')
node=shutil.which('node')
if not node:sys.exit('Node.js 20+ erforderlich (WebCrypto).')
if not sys.stdin.isatty():sys.exit('Bitte in einem lokalen Terminal starten (verdeckte Passworteingabe).')
pw=getpass.getpass('Tresor-Passwort: ')
sys.exit(subprocess.run([node,str(pathlib.Path(__file__).with_suffix('.js')),sys.argv[1],sys.argv[2]],input=pw.encode('utf-8')).returncode)
