"""Print a random 128-bit hex token for one pilot's local configuration."""

import secrets


if __name__ == "__main__":
    print(secrets.token_hex(16))
