import pytest

from sqlalchemy_declarative_extensions.alembic.base import render_str


@pytest.mark.parametrize(
    "value",
    [
        "SELECT 1;",
        "SELECT '\\\\';",
        "SELECT '\\n', '\\x00', '\\N{DASH}';",
        'SELECT \'"""\';',
        'CREATE SCHEMA "foo"',
        "ends with a backslash \\",
        "carriage\r\nreturn",
        "{braces}",
    ],
)
def test_round_trip(value):
    rendered = render_str(value)
    assert eval(rendered) == value


def test_readable():
    value = 'SELECT "foo"\nFROM bar;'
    assert render_str(value) == f'"""{value}"""'


@pytest.mark.parametrize(
    "value",
    [
        "PASSWORD '{os.environ[\"PW\"]}';",
        'CREATE ROLE "{weird}\\\\" PASSWORD \'{os.environ["PW"]}\';',
        'CREATE ROLE """{os.environ["PW"]}"',
    ],
)
def test_round_trip_placeholders(value):
    placeholder = '{os.environ["PW"]}'
    rendered = render_str(value, placeholders=[placeholder])
    assert rendered.startswith('f"""')

    environ = {"PW": "{secret}"}
    expected = value.replace(placeholder, "{secret}")
    assert eval(rendered, {"os": type("os", (), {"environ": environ})}) == expected
