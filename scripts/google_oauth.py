"""รันครั้งเดียว: python scripts/google_oauth.py
ต้องมี client_secret.json (จาก Google Cloud Console > OAuth client ID > Desktop app)
ผลลัพธ์: token.json สำหรับให้ app/google_sync.py ใช้ (GOOGLE_AUTH_MODE=oauth)
"""

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/spreadsheets",
]


def main():
    flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
    creds = flow.run_local_server(port=0)

    with open("token.json", "w") as f:
        f.write(creds.to_json())

    print("Saved token.json")


if __name__ == "__main__":
    main()
