from io import BytesIO
from PIL import Image
from research_knowledge.tasks import _bounded_image,IMAGE_MAX_BYTES,IMAGE_MIN_DIMENSION


def _make_png(path,size,*,noisy=False):
    image=Image.new('RGB',size,'white')
    pixels=image.load()
    if noisy:
        # Flat background with scattered colored speckle, like a chart with lines/text on
        # whitespace rather than a photo - pure random noise has no redundancy and is not
        # representative of what JPEG actually compresses well in this pipeline.
        import random
        rng=random.Random(0)
        for _ in range(size[0]*size[1]//20):
            x=rng.randrange(size[0]);y=rng.randrange(size[1])
            pixels[x,y]=(rng.randrange(256),rng.randrange(256),rng.randrange(256))
    image.save(path,format='PNG')
    return path


def _make_dense_png(path,size):
    # Full random noise: an unrealistic worst case (no flat regions at all) used only to
    # exercise the resize-fallback path when even floor-quality JPEG can't hit a tiny budget.
    import os
    width,height=size
    image=Image.frombytes('RGB',(width,height),os.urandom(width*height*3))
    image.save(path,format='PNG')
    return path


def test_small_image_passes_through_unchanged(tmp_path):
    path=_make_png(tmp_path/'small.png',(50,50))
    raw=path.read_bytes()
    data,mime=_bounded_image(path)
    assert data==raw
    assert mime=='image/png'


def test_oversized_image_is_reencoded_under_budget(tmp_path):
    path=_make_png(tmp_path/'big.png',(900,700),noisy=True)
    assert len(path.read_bytes())>IMAGE_MAX_BYTES
    data,mime=_bounded_image(path)
    assert mime=='image/jpeg'
    assert len(data)<=IMAGE_MAX_BYTES
    with Image.open(BytesIO(data)) as reencoded:
        assert reencoded.format=='JPEG'


def test_original_asset_on_disk_is_never_modified(tmp_path):
    path=_make_png(tmp_path/'big.png',(900,700),noisy=True)
    before=path.read_bytes()
    _bounded_image(path)
    assert path.read_bytes()==before


def test_quality_stepping_preserves_resolution_before_resizing(tmp_path):
    # A real, information-dense chart compresses well below budget via JPEG quality
    # alone at full resolution; this must not fall through to pixel downscaling.
    path=_make_png(tmp_path/'chart.png',(857,365),noisy=True)
    data,mime=_bounded_image(path)
    with Image.open(BytesIO(data)) as reencoded:
        assert reencoded.size==(857,365)


def test_extreme_image_falls_back_to_resizing_at_floor_quality(tmp_path):
    path=_make_dense_png(tmp_path/'huge.png',(1200,900))
    data,mime=_bounded_image(path,max_bytes=5_000,min_dimension=200)
    with Image.open(BytesIO(data)) as reencoded:
        assert max(reencoded.size)<=400
