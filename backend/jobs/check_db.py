import sys

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database import DatabaseConfigError, create_database_engine


def main() -> int:
    try:
        engine = create_database_engine()
    except DatabaseConfigError as error:
        print(error)
        return 1

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1")).scalar_one()
            print("Kết nối PostgreSQL Supabase qua TLS thành công.")
            revision_table = connection.scalar(text("SELECT to_regclass('public.goldwise_alembic_version')"))
            if revision_table is None:
                print("Chưa tìm thấy bảng phiên bản migration GoldWise.")
                return 0

            roles = connection.execute(text("""
                SELECT rolname,
                       has_schema_privilege(oid, 'goldwise', 'USAGE') AS schema_access,
                       has_table_privilege(oid, 'public.goldwise_alembic_version', 'SELECT') AS version_access
                FROM pg_roles
                WHERE rolname IN ('anon', 'authenticated', 'service_role')
            """)).all()
            if len(roles) != 3 or any(role.schema_access or role.version_access for role in roles):
                print("Kiểm tra quyền Data API thất bại.")
                return 1

            private_rls = connection.scalar(text("""
                SELECT count(*) FROM pg_tables
                WHERE schemaname = 'goldwise' AND tablename IN ('users', 'transactions') AND rowsecurity
            """))
            if private_rls != 2:
                print("Kiểm tra RLS trên bảng riêng tư thất bại.")
                return 1
            print("Đã kiểm tra quyền truy cập schema và RLS của hai bảng riêng tư.")
    except SQLAlchemyError as error:
        print(f"Kiểm tra DB thất bại ({type(error).__name__}). Kiểm tra URI, mật khẩu, chứng chỉ và mạng.")
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
