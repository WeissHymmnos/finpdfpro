import gc

def force_gc() -> None:
    try:
        import paddle
        if hasattr(paddle, "device") and hasattr(paddle.device, "cuda") and hasattr(paddle.device.cuda, "empty_cache"):
            paddle.device.cuda.empty_cache()
    except ImportError:
        pass
    gc.collect()

def release_page_resources(*objs) -> None:
    for obj in objs:
        if isinstance(obj, list):
            obj.clear()
        elif isinstance(obj, dict):
            obj.clear()
    objs = None
    force_gc()
