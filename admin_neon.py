import os

os.environ["SECRET_KEY"] = "test123"
os.environ["DATABASE_URL"] = "postgresql://neondb_owner:npg_zOb7n0RTKNua@ep-hidden-cloud-bivm0q15-pooler.c-5.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"

import runpy
runpy.run_path("create_admin.py", run_name="__main__")

print("HO GAYA - ADMIN BAN GAYA")