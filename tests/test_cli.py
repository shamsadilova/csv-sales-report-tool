from salesreport import cli

HEADER = "order_id,date,product,region,quantity,unit_price,currency\n"


def test_reports_a_single_file(csv_file, capsys):
    path = csv_file(HEADER + "A-1,2024-01-03,Keyboard,Lisbon,2,89.90,EUR\n")

    assert cli.main([str(path), "--no-convert"]) == 0
    out = capsys.readouterr().out
    assert "Sales report" in out
    assert "179.80 EUR" in out


def test_reports_a_folder(tmp_path, capsys):
    (tmp_path / "jan.csv").write_text(HEADER + "A-1,2024-01-03,Keyboard,Lisbon,1,100.00,EUR\n")
    (tmp_path / "feb.csv").write_text(HEADER + "B-1,2024-02-03,Monitor,Porto,1,200.00,EUR\n")

    assert cli.main([str(tmp_path), "--no-convert"]) == 0
    out = capsys.readouterr().out
    assert "feb.csv: 1 row(s) accepted" in out
    assert "300.00 EUR" in out


def test_missing_file_exits_with_1(capsys):
    assert cli.main(["does-not-exist.csv", "--no-convert"]) == 1

    captured = capsys.readouterr()
    assert "Error: File not found" in captured.err
    assert captured.out == ""


def test_strict_mode_fails_when_rows_are_skipped(csv_file, capsys):
    path = csv_file(HEADER + "A-1,2024-01-03,Keyboard,Lisbon,2,89.90,EUR\n"
                             ",2024-01-04,Monitor,Porto,1,249.00,EUR\n")

    assert cli.main([str(path), "--no-convert"]) == 0
    assert cli.main([str(path), "--no-convert", "--strict"]) == 1
    assert "Skipped 1 row(s)" in capsys.readouterr().out


def test_writes_csv_and_json(csv_file, tmp_path, capsys):
    path = csv_file(HEADER + "A-1,2024-01-03,Keyboard,Lisbon,2,89.90,EUR\n")
    csv_out = tmp_path / "out" / "r.csv"
    json_out = tmp_path / "out" / "r.json"

    assert cli.main([str(path), "--no-convert", "--csv", str(csv_out), "--json", str(json_out)]) == 0

    assert csv_out.exists() and json_out.exists()
    assert "CSV written to" in capsys.readouterr().out


def test_rate_api_failure_falls_back_with_a_warning(csv_file, capsys, monkeypatch, tmp_path):
    """Offline with no cache: the report still prints, the warning goes to stderr."""
    path = csv_file(HEADER + "A-1,2024-01-03,Keyboard,London,1,100.00,GBP\n")
    monkeypatch.setattr("salesreport.rates.CACHE_FILE", tmp_path / "empty.json")

    exit_code = cli.main([str(path), "--offline"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Warning:" in captured.err
    assert "unconverted" in captured.err
    assert "100.00" in captured.out


def test_top_option_limits_the_product_list(tmp_path, capsys):
    rows = [HEADER]
    for index in range(1, 6):
        rows.append(f"A-{index},2024-01-0{index},Product{index},Lisbon,1,{index * 10}.00,EUR\n")
    path = tmp_path / "many.csv"
    path.write_text("".join(rows), encoding="utf-8")

    cli.main([str(path), "--no-convert", "--top", "2"])
    out = capsys.readouterr().out

    assert "Product5" in out
    assert "Product1" not in out.split("By region")[0]
