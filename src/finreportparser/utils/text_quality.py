def cjk_ratio(text: str) -> float:
    if not text:
        return 0.0
    cjk_count = sum(1 for char in text if '\u4e00' <= char <= '\u9fff')
    return cjk_count / len(text)

def is_garbled_chinese(text: str, threshold: float = 0.30) -> bool:
    if not text:
        return False
    
    garbled_count = 0
    for char in text:
        if char == '\ufffd':
            garbled_count += 1
        elif '\ue000' <= char <= '\uf8ff':
            garbled_count += 1
        elif not char.isprintable() and char not in '\n\r\t':
            garbled_count += 1
            
    if (garbled_count / len(text)) > threshold:
        return True
        
    cjk_count = sum(1 for char in text if '\u4e00' <= char <= '\u9fff')
    if cjk_count > 0:
        if (cjk_count / len(text)) < threshold:
            return True
            
    return False
