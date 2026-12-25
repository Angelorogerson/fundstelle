from tests.fixtures.injection import TARGET, make_pdf

TARGET.write_bytes(make_pdf())
