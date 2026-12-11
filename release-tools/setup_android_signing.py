"""One-time Android signing setup. Run locally, never in GitHub Actions.
Requires Python 3.10+, JDK keytool, and optionally authenticated GitHub CLI.
Private key material is written only to a new local directory, never printed.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess

REPO = "advsahilsayyad-dev/Adv-Sahil-OS"
ALIAS = "adv-sahil-release"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path,
                        help="New private directory OUTSIDE the git checkout and cloud-synced folders")
    parser.add_argument("--upload", action="store_true",
                        help="Configure GitHub repository secret and public certificate variable using gh")
    args = parser.parse_args()
    folder = args.directory.expanduser().resolve()
    if any((parent / ".git").exists() for parent in [folder, *folder.parents]):
        raise SystemExit("Choose a directory outside the repository.")
    if folder.exists():
        raise SystemExit("Directory already exists. Do not replace an existing signing identity.")
    keytool = shutil.which("keytool")
    gh = shutil.which("gh") if args.upload else None
    if not keytool or (args.upload and not gh):
        raise SystemExit("Install JDK keytool and, for --upload, GitHub CLI.")
    if gh:
        subprocess.run([gh, "auth", "status"], check=True)
        subprocess.run([gh, "repo", "view", REPO], check=True, stdout=subprocess.DEVNULL)
        existing = subprocess.check_output([gh, "secret", "list", "--repo", REPO, "--json", "name"], text=True)
        names = {x["name"] for x in json.loads(existing)}
        if names.intersection({"ADV_ANDROID_SIGNING_BUNDLE", "ANDROID_KEYSTORE_BASE64",
                               "ANDROID_DEBUG_KEYSTORE_BASE64"}):
            raise SystemExit("Signing secret already exists. Do not rotate an existing identity.")
    folder.mkdir(mode=0o700, parents=False)
    key = folder / "release.p12"
    password = secrets.token_hex(32)
    env = dict(os.environ, ADV_KEY_PASSWORD=password)
    subprocess.run([keytool, "-genkeypair", "-alias", ALIAS,
        "-keyalg", "RSA", "-keysize", "3072", "-validity", "10950",
        "-storetype", "PKCS12", "-keystore", str(key),
        "-storepass:env", "ADV_KEY_PASSWORD", "-keypass:env", "ADV_KEY_PASSWORD",
        "-dname", "CN=Adv Sahil OS Private Release", "-noprompt"], env=env, check=True)
    key.chmod(0o600)
    cert = subprocess.check_output([keytool, "-exportcert", "-alias", ALIAS,
        "-storetype", "PKCS12", "-keystore", str(key), "-storepass:env",
        "ADV_KEY_PASSWORD"], env=env)
    fingerprint = hashlib.sha256(cert).hexdigest()
    bundle = json.dumps({"keystore_base64": base64.b64encode(key.read_bytes()).decode("ascii"),
                         "store_password": password, "alias": ALIAS, "key_password": password})
    bundle_path = folder / "signing-bundle.json"
    fd = os.open(bundle_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write(bundle)
    (folder / "certificate-sha256.txt").write_text(fingerprint + "\n", encoding="ascii")
    if gh:
        subprocess.run([gh, "secret", "set", "ADV_ANDROID_SIGNING_BUNDLE", "--repo", REPO],
                       input=bundle, text=True, check=True)
        subprocess.run([gh, "variable", "set", "ADV_ANDROID_CERT_SHA256", "--repo", REPO,
                       "--body", fingerprint], check=True)
        print("GitHub signing secret and certificate pin configured.")
    else:
        print("Set repository Actions secret ADV_ANDROID_SIGNING_BUNDLE from the JSON file.")
        print("Set repository Actions variable ADV_ANDROID_CERT_SHA256 from certificate-sha256.txt.")
    print("Public certificate SHA-256:", fingerprint)
    print("Keep the private directory in a secure encrypted backup, not in Git or public/cloud folders.")
    print("A new key cannot update a previously installed APK signed with a different key.")

if __name__ == "__main__":
    main()
