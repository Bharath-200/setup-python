"""Exercise the same cryptography native extension before and after bundling."""

import cryptography
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


encryptor = Cipher(algorithms.AES(b"0" * 32), modes.ECB()).encryptor()
ciphertext = encryptor.update(b"1" * 16) + encryptor.finalize()
assert len(ciphertext) == 16
print(f"cryptography {cryptography.__version__}: native encryption succeeded")
