from app.security import hash_password
from getpass import getpass

password = getpass("Enter your admin password: ")

hashed = hash_password(password)

print("Generated bcrypt hash:")
print(hashed)
