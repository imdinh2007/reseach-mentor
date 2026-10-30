from mentor.methods.content import load_designs, load_scales, load_tests


def test_authored_content_loads_and_links_are_valid():
    designs = load_designs()
    tests = load_tests()
    scales = load_scales()
    ids = {item.id for item in tests}
    assert len(designs) >= 14
    assert len(tests) == 20
    assert len(scales) == 5
    assert all(not item.alternative or item.alternative in ids for item in tests)
    assert all(item.title and item.title_vi and item.fits_when_vi for item in designs)
    assert all(1 <= len(item.why.split()) <= 25 for item in tests)
    assert all(2 <= len(item.assumptions) <= 4 for item in tests)
    assert all(len(item.assumptions_vi) == len(item.assumptions) for item in tests)
    assert all(item.effect_size_vi and item.effect_size for item in tests)
    assert all(
        "Đáp ứng giả định thiết kế và phân phối phù hợp" not in assumption
        for item in tests
        for assumption in item.assumptions_vi
    )
    assert all(item.report_template and "[" in item.report_template for item in tests)
    assert all("“" not in item.effect_size and "’" not in item.effect_size for item in tests)
    assert all(item.sample_guide and item.sample_guide_vi for item in designs)
    explanatory = next(item for item in designs if item.id == "explanatory_sequential")
    assert len(explanatory.aims) == len(set(explanatory.aims))
