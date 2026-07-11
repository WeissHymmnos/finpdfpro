from typing import List, Optional
from finreportparser.types import PageResult, BlockType, PageBlock

def _get_table_columns(markdown: str) -> int:
    lines = markdown.strip().split('\n')
    if not lines:
        return 0
    return lines[0].count('|') - 1

def _get_table_header(markdown: str) -> str:
    lines = markdown.strip().split('\n')
    if not lines:
        return ""
    return lines[0]

def _merge_markdown_tables(table1: str, table2: str) -> str:
    lines1 = table1.strip().split('\n')
    lines2 = table2.strip().split('\n')
    
    if len(lines2) > 2 and set(lines2[1].strip().replace('|', '').replace('-', '').replace(' ', '')) == set():
        lines2 = lines2[2:]
    elif len(lines2) > 1 and '|' in lines2[0]:
        lines2 = lines2[1:]
        
    return '\n'.join(lines1 + lines2)

def merge_continued_tables(pages: List[PageResult]) -> List[PageResult]:
    if not pages:
        return pages
        
    for i in range(len(pages) - 1):
        current_page = pages[i]
        next_page = pages[i + 1]
        
        if not current_page.blocks or not next_page.blocks:
            continue
            
        last_block = current_page.blocks[-1]
        first_block = next_page.blocks[0]
        
        if last_block.type == BlockType.TABLE and first_block.type == BlockType.TABLE:
            if last_block.text and first_block.text:
                cols1 = _get_table_columns(last_block.text)
                cols2 = _get_table_columns(first_block.text)
                
                header1 = _get_table_header(last_block.text)
                header2 = _get_table_header(first_block.text)
                
                if cols1 > 0 and cols1 == cols2 and header1 == header2:
                    merged_text = _merge_markdown_tables(last_block.text, first_block.text)
                    
                    last_block.text = merged_text
                    if not last_block.metadata:
                        last_block.metadata = {}
                    
                    source_pages = last_block.metadata.get('source_pages', [current_page.page_num])
                    if next_page.page_num not in source_pages:
                        source_pages.append(next_page.page_num)
                    last_block.metadata['source_pages'] = source_pages
                    
                    next_page.blocks.pop(0)
                    
    return pages
