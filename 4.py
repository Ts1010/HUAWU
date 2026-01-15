import re
import os
from pathlib import Path


def process_document_with_range_answers(text):
    """
    处理格式：任意题目范围 -> 对应的答案范围 -> 继续题目 -> 答案...
    支持任意范围如：1-46、1-50等
    支持题目格式：1.题目、1题目、1 题目等
    支持答案格式：1-5ABCDA 或 1-5 ABCDA 或 1-5 A B C D A
    支持答案跨越多行：第一行1-5 6-10，第二行11-15
    保持原答案位置不变
    """

    # 先按行处理，提取答案信息
    lines = text.split('\n')

    # 存储答案块信息：起始行号，结束行号，答案字典
    answer_blocks = []
    current_answer_block = []
    current_answer_start = -1
    answer_block_data = []

    # 第一步：识别所有答案块
    for i, line in enumerate(lines):
        # 检查是否是答案行
        if re.search(r'\d+\s*-\s*\d+\s*[A-Z\s]*[A-Z]', line.strip()):
            if not current_answer_block:  # 新的答案块开始
                current_answer_start = i
            current_answer_block.append(line.strip())
        else:
            if current_answer_block:  # 答案块结束
                # 合并答案行
                merged_answer = ' '.join(current_answer_block)
                # 解析答案
                answer_dict = parse_range_answers(merged_answer)
                # 存储答案块信息
                answer_blocks.append({
                    'start': current_answer_start,
                    'end': i - 1,
                    'text': merged_answer,
                    'dict': answer_dict,
                    'lines': current_answer_block.copy()
                })
                current_answer_block = []
                current_answer_start = -1

    # 处理最后一个答案块
    if current_answer_block:
        merged_answer = ' '.join(current_answer_block)
        answer_dict = parse_range_answers(merged_answer)
        answer_blocks.append({
            'start': current_answer_start,
            'end': len(lines) - 1,
            'text': merged_answer,
            'dict': answer_dict,
            'lines': current_answer_block.copy()
        })

    print(f"识别到 {len(answer_blocks)} 个答案块")
    for i, block in enumerate(answer_blocks):
        print(
            f"  答案块{i + 1}: 第{block['start'] + 1}-{block['end'] + 1}行, 题目范围: {list(block['dict'].keys())[:3]}...")

    # 第二步：按答案块分组处理题目
    result_lines = []
    current_pos = 0
    processed_answer_blocks = 0

    for block_idx, block in enumerate(answer_blocks):
        # 处理答案块前面的内容
        if block['start'] > current_pos:
            for i in range(current_pos, block['start']):
                result_lines.append(lines[i])

        # 现在我们需要找到这个答案块对应的题目
        # 查找答案块前面的题目行
        question_start = block['start'] - 1
        question_lines = []
        question_numbers = []

        # 向上查找，直到遇到非题目行或文件开头
        while question_start >= 0:
            line = lines[question_start].strip()
            # 检查是否是题目行
            if is_question_line(line):
                # 提取题目编号
                q_num = extract_question_number(line)
                if q_num:
                    question_lines.insert(0, lines[question_start])
                    question_numbers.insert(0, q_num)
                question_start -= 1
            else:
                break

        print(f"答案块{block_idx + 1}: 找到 {len(question_numbers)} 个题目")

        # 处理这些题目行，插入答案
        for q_line in question_lines:
            processed_line = insert_answer_to_question_line(q_line, block['dict'])
            result_lines.append(processed_line)

        # 添加原答案行（保持不变）
        for i in range(block['start'], block['end'] + 1):
            result_lines.append(lines[i])

        current_pos = block['end'] + 1
        processed_answer_blocks += 1

    # 处理最后一个答案块之后的内容
    if current_pos < len(lines):
        for i in range(current_pos, len(lines)):
            result_lines.append(lines[i])

    # 如果没有找到答案块，使用原来的处理逻辑
    if processed_answer_blocks == 0:
        print("未识别到答案块，使用原有处理逻辑")
        return process_document_with_range_answers_fallback(text)

    return '\n'.join(result_lines)


def process_document_with_range_answers_fallback(text):
    """备用处理逻辑"""
    lines = text.split('\n')
    result_lines = []
    i = 0

    while i < len(lines):
        line = lines[i]

        # 检查是否是答案行
        if re.search(r'\d+\s*-\s*\d+\s*[A-Z\s]*[A-Z]', line.strip()):
            # 开始收集答案块
            answer_block = [line.strip()]
            start_idx = i

            # 收集后续的答案行
            j = i + 1
            while j < len(lines):
                next_line = lines[j].strip()
                if re.search(r'\d+\s*-\s*\d+\s*[A-Z\s]*[A-Z]', next_line):
                    answer_block.append(next_line)
                    j += 1
                else:
                    break

            # 合并并解析答案
            merged_answer = ' '.join(answer_block)
            answer_dict = parse_range_answers(merged_answer)

            # 查找前面的题目行
            question_lines = []
            question_nums = []

            # 向上查找题目行
            k = start_idx - 1
            while k >= 0:
                line_k = lines[k].strip()
                if is_question_line(line_k):
                    q_num = extract_question_number(line_k)
                    if q_num:
                        question_lines.insert(0, lines[k])
                        question_nums.insert(0, q_num)
                    k -= 1
                else:
                    break

            # 处理题目行
            for q_line in question_lines:
                processed_line = insert_answer_to_question_line(q_line, answer_dict)
                result_lines.append(processed_line)

            # 添加原答案行
            for idx in range(start_idx, j):
                result_lines.append(lines[idx])

            i = j
        else:
            result_lines.append(line)
            i += 1

    return '\n'.join(result_lines)


def is_question_line(line):
    """检查是否是题目行"""
    line = line.strip()
    if not line:
        return False

    # 检查多种题目格式
    patterns = [
        r'^\d+[\.、．\)）:]',  # 数字+标点
        r'^\d+\s+[^\d]',  # 数字+空格+非数字
        r'^\d+[^\d\.\s]',  # 数字直接接非数字字符
    ]

    for pattern in patterns:
        if re.search(pattern, line):
            return True

    return False


def extract_question_number(line):
    """从题目行中提取题目编号"""
    line = line.strip()

    # 尝试多种格式
    patterns = [
        r'^(\d+)[\.、．\)）:]',  # 数字+标点
        r'^(\d+)\s+',  # 数字+空格
        r'^(\d+)',  # 纯数字开头
    ]

    for pattern in patterns:
        match = re.match(pattern, line)
        if match:
            return int(match.group(1))

    return None


def insert_answer_to_question_line(line, answer_dict):
    """在单行题目中插入答案"""
    if not answer_dict:
        return line

    # 提取题目编号
    q_num = extract_question_number(line)
    if not q_num or q_num not in answer_dict:
        return line

    # 在题目前插入答案
    # 保持原有格式，只在前面添加答案标记
    answer = answer_dict[q_num]

    # 匹配题目编号和后续内容
    match = re.match(r'^(\s*)(\d+)([\.、．\)）:]?\s*)(.*)', line)
    if match:
        space, num_str, separator, content = match.groups()
        # 如果有分隔符，保留它；如果没有，添加一个点
        if not separator.strip():
            separator = '. '
        return f"{space}{num_str}{separator}【答案：{answer}】 {content}"

    # 如果没有匹配到上面的格式，尝试其他格式
    match = re.match(r'^(\s*)(\d+)(\s+)(.*)', line)
    if match:
        space, num_str, separator, content = match.groups()
        return f"{space}{num_str}{separator}【答案：{answer}】 {content}"

    # 如果都不匹配，直接在开头插入答案
    return f"{line} 【答案：{answer}】"


def parse_range_answers(answer_line):
    """解析范围答案，支持多种格式"""
    answer_dict = {}

    # 移除多余空白
    answer_line = re.sub(r'\s+', ' ', answer_line.strip())

    # 使用更灵活的正则表达式匹配
    pattern = r'(\d+)\s*-\s*(\d+)\s*((?:[A-Z]\s*)+)'
    range_answers = re.findall(pattern, answer_line)

    if not range_answers:
        # 尝试另一种格式：数字-数字后面直接跟字母（没有空格）
        pattern = r'(\d+)-(\d+)([A-Z]+)'
        range_answers = re.findall(pattern, answer_line)

    if not range_answers:
        return answer_dict

    for start_str, end_str, answers_str in range_answers:
        start = int(start_str)
        end = int(end_str)

        # 清理答案字符串，移除所有空格
        answers_str_clean = re.sub(r'\s+', '', answers_str)

        expected_count = end - start + 1
        actual_count = len(answers_str_clean)

        if actual_count == expected_count:
            for idx, answer in enumerate(answers_str_clean):
                question_num = start + idx
                answer_dict[question_num] = answer
        else:
            print(f"警告：答案数量不匹配，范围{start}-{end}有{expected_count}题，但答案有{actual_count}个")
            # 尝试处理空格分隔的答案
            if ' ' in answers_str:
                answers_list = [a.strip() for a in answers_str.split() if a.strip()]
                if len(answers_list) == expected_count:
                    for idx, answer in enumerate(answers_list):
                        question_num = start + idx
                        answer_dict[question_num] = answer
                else:
                    # 即使数量不匹配，也尝试分配已有的答案
                    for idx in range(min(expected_count, actual_count)):
                        question_num = start + idx
                        answer_dict[question_num] = answers_str_clean[idx]
            else:
                # 即使数量不匹配，也尝试分配已有的答案
                for idx in range(min(expected_count, actual_count)):
                    question_num = start + idx
                    answer_dict[question_num] = answers_str_clean[idx]

    return answer_dict


def validate_document_structure(text):
    """验证文档结构"""
    lines = text.split('\n')

    # 检测答案行
    answer_lines = []
    for i, line in enumerate(lines):
        if re.search(r'\d+\s*-\s*\d+\s*[A-Z\s]*[A-Z]', line.strip()):
            answer_lines.append((i + 1, line.strip()))

    # 检测题目行
    question_counts = []
    question_numbers = []
    current_count = 0
    current_numbers = []

    for i, line in enumerate(lines):
        line = line.strip()
        # 跳过答案行
        if re.search(r'\d+\s*-\s*\d+\s*[A-Z\s]*[A-Z]', line):
            if current_count > 0:
                question_counts.append(current_count)
                question_numbers.append(current_numbers.copy())
                current_count = 0
                current_numbers = []
            continue

        # 检查是否是题目行
        if is_question_line(line):
            # 提取题目编号
            q_num = extract_question_number(line)
            if q_num:
                current_numbers.append(q_num)
                current_count += 1
        elif current_count > 0 and line == '':
            # 空行可能分隔题目块
            question_counts.append(current_count)
            question_numbers.append(current_numbers.copy())
            current_count = 0
            current_numbers = []

    if current_count > 0:
        question_counts.append(current_count)
        question_numbers.append(current_numbers)

    # 分析结果
    print("=" * 60)
    print("文档结构分析")
    print("=" * 60)

    print(f"找到 {len(answer_lines)} 个答案行:")
    for line_num, content in answer_lines:
        print(f"  第{line_num:3}行: {content[:60]}{'...' if len(content) > 60 else ''}")

    print(f"\n找到 {len(question_counts)} 个题目块:")
    for i, (count, numbers) in enumerate(zip(question_counts, question_numbers)):
        if numbers:
            if len(numbers) > 5:
                print(f"  第{i + 1}个题目块: {count} 题 (编号: {numbers[0]}~{numbers[-1]})")
            else:
                print(f"  第{i + 1}个题目块: {count} 题 (编号: {', '.join(map(str, numbers))})")
        else:
            print(f"  第{i + 1}个题目块: {count} 题")

    print("=" * 60)


def process_document_file(input_file, output_file=None):
    """处理单个文件"""
    try:
        # 检查输入文件是否存在
        if not os.path.exists(input_file):
            print(f"错误：输入文件 '{input_file}' 不存在！")
            return False

        # 尝试不同编码读取文件
        encodings = ['utf-8', 'gbk', 'gb2312', 'utf-8-sig', 'latin-1']
        text = None

        for encoding in encodings:
            try:
                with open(input_file, 'r', encoding=encoding) as f:
                    text = f.read()
                if encoding != 'utf-8':
                    print(f"检测到 {encoding} 编码，已成功读取")
                break
            except UnicodeDecodeError:
                continue

        if text is None:
            print("错误：无法读取文件，请检查文件编码")
            return False

        print(f"\n正在处理文件: {input_file}")
        print(f"文件大小: {len(text)} 字符，{len(text.split('/n'))} 行")

        # 验证文档结构
        validate_document_structure(text)

        # 处理文本（保持答案位置不变）
        processed_text = process_document_with_range_answers(text)

        # 确定输出文件名
        if output_file is None:
            input_path = Path(input_file)
            output_file = input_path.parent / f"processed_{input_path.name}"

        # 写入输出文件
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(processed_text)

        # 统计处理结果
        input_lines = len(text.split('\n'))
        output_lines = len(processed_text.split('\n'))
        answer_insertions = processed_text.count('【答案：')
        original_answer_lines = len(
            [l for l in text.split('\n') if re.search(r'\d+\s*-\s*\d+\s*[A-Z\s]*[A-Z]', l.strip())])

        print(f"\n处理完成！")
        print(f"输入文件行数: {input_lines}")
        print(f"输出文件行数: {output_lines}")
        print(f"插入答案数量: {answer_insertions}")
        print(f"原答案行数量: {original_answer_lines}")
        print(f"结果已保存到: {output_file}")

        # 显示处理后的前10行作为预览
        print("\n处理后内容预览:")
        print("-" * 60)
        preview_lines = processed_text.split('\n')
        displayed = 0

        # 显示带答案的题目行
        for i, line in enumerate(preview_lines):
            if line.strip() and '【答案：' in line:
                print(f"{i + 1:3}: {line[:80]}{'...' if len(line) > 80 else ''}")
                displayed += 1
                if displayed >= 5:
                    break

        # 显示原答案行位置
        print("\n原答案行位置预览:")
        print("-" * 30)
        displayed = 0
        for i, line in enumerate(preview_lines):
            if line.strip() and re.search(r'\d+\s*-\s*\d+\s*[A-Z\s]*[A-Z]', line.strip()):
                print(f"{i + 1:3}: {line[:80]}{'...' if len(line) > 80 else ''}")
                displayed += 1
                if displayed >= 3:
                    break

        print("-" * 60)

        return True

    except Exception as e:
        print(f"处理过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        return False


def batch_process_files(input_dir, output_dir=None, file_ext=".txt"):
    """批量处理多个文件"""
    try:
        input_path = Path(input_dir)

        # 检查输入目录是否存在
        if not input_path.exists():
            print(f"错误：输入目录 '{input_dir}' 不存在！")
            return

        # 确定输出目录
        if output_file is None:
            output_file = input_path.parent / f"processed_{input_path.name}"
        else:
            output_file = Path(output_file)

        # 创建输出目录
        output_file.mkdir(parents=True, exist_ok=True)

        # 查找所有匹配的文件
        if file_ext.startswith('*'):
            file_ext = file_ext[1:]
        files = list(input_path.glob(f"*{file_ext}"))

        if not files:
            print(f"警告：在 '{input_dir}' 中没有找到 {file_ext} 文件！")
            return

        print(f"找到 {len(files)} 个文件需要处理...")
        print("=" * 60)

        success_count = 0
        fail_count = 0

        for file in files:
            print(f"\n处理文件: {file.name}")
            output_file = output_dir / f"processed_{file.name}"

            if process_document_file(file, output_file):
                success_count += 1
            else:
                fail_count += 1

        print("\n" + "=" * 60)
        print("批量处理完成！")
        print(f"成功处理: {success_count} 个文件")
        print(f"处理失败: {fail_count} 个文件")
        print(f"输出目录: {output_dir}")

    except Exception as e:
        print(f"批量处理过程中发生错误: {e}")


def preview_processing(input_file, preview_lines=30):
    """预览处理结果（不保存文件）"""
    try:
        # 尝试不同编码读取文件
        encodings = ['utf-8', 'gbk', 'gb2312', 'utf-8-sig', 'latin-1']
        text = None

        for encoding in encodings:
            try:
                with open(input_file, 'r', encoding=encoding) as f:
                    text = f.read()
                break
            except UnicodeDecodeError:
                continue

        if text is None:
            print("错误：无法读取文件，请检查文件编码")
            return False

        print(f"\n文件预览: {input_file}")
        print("=" * 60)
        print("原始内容前30行:")
        print("-" * 30)

        # 显示原始内容
        lines = text.split('\n')
        for i, line in enumerate(lines[:preview_lines]):
            if line.strip():
                # 标记答案行
                if re.search(r'\d+\s*-\s*\d+\s*[A-Z\s]*[A-Z]', line.strip()):
                    print(f"{i + 1:3} [答案行]: {line}")
                else:
                    print(f"{i + 1:3}: {line}")

        if len(lines) > preview_lines:
            print(f"... 还有 {len(lines) - preview_lines} 行未显示")

        print("\n" + "-" * 60)
        print("处理后的内容前30行:")
        print("-" * 30)

        # 处理并显示处理后的内容
        processed_text = process_document_with_range_answers(text)
        processed_lines = processed_text.split('\n')

        for i, line in enumerate(processed_lines[:preview_lines]):
            if line.strip():
                if '【答案：' in line:
                    print(f"{i + 1:3} [带答案]: {line}")
                elif re.search(r'\d+\s*-\s*\d+\s*[A-Z\s]*[A-Z]', line.strip()):
                    print(f"{i + 1:3} [原答案行]: {line}")
                else:
                    print(f"{i + 1:3}: {line}")

        if len(processed_lines) > preview_lines:
            print(f"... 还有 {len(processed_lines) - preview_lines} 行未显示")

        print("\n" + "-" * 60)
        answer_count = processed_text.count('【答案：')
        print(f"统计: 共插入 {answer_count} 个答案，原答案行保持不变")

        return True

    except Exception as e:
        print(f"预览过程中发生错误: {e}")
        return False


def interactive_mode():
    """交互模式"""
    print("选择题答案处理工具 (保持答案位置版)")
    print("=" * 70)
    print("特点:")
    print("1. 提取答案插入到题目前面")
    print("2. 保持原答案行位置不变")
    print("3. 支持任意题目范围和多种格式")
    print("=" * 70)

    while True:
        print("\n请选择操作:")
        print("1. 处理单个文件")
        print("2. 批量处理目录下的所有文件")
        print("3. 预览处理效果")
        print("4. 验证文档结构")
        print("5. 退出")

        choice = input("\n请输入选项 (1-5): ").strip()

        if choice == "1":
            input_file = input("请输入输入文件路径: ").strip()
            if not os.path.exists(input_file):
                print("文件不存在，请重新输入")
                continue

            output_file = input("请输入输出文件路径 (直接回车使用默认名称): ").strip()
            if not output_file:
                output_file = None

            process_document_file(input_file, output_file)

        elif choice == "2":
            input_dir = input("请输入输入目录路径: ").strip()
            if not os.path.exists(input_dir):
                print("目录不存在，请重新输入")
                continue

            output_dir = input("请输入输出目录路径 (直接回车使用默认名称): ").strip()
            if not output_dir:
                output_dir = None

            file_ext = input("请输入文件扩展名 (默认 .txt): ").strip()
            if not file_ext:
                file_ext = ".txt"

            batch_process_files(input_dir, output_dir, file_ext)

        elif choice == "3":
            input_file = input("请输入要预览的文件路径: ").strip()
            if not os.path.exists(input_file):
                print("文件不存在，请重新输入")
                continue
            preview_processing(input_file)

        elif choice == "4":
            input_file = input("请输入要验证的文件路径: ").strip()
            if not os.path.exists(input_file):
                print("文件不存在，请重新输入")
                continue

            try:
                with open(input_file, 'r', encoding='utf-8') as f:
                    text = f.read()
            except:
                try:
                    with open(input_file, 'r', encoding='gbk') as f:
                        text = f.read()
                except:
                    print("无法读取文件，请检查文件编码")
                    continue

            validate_document_structure(text)

        elif choice == "5":
            print("感谢使用，再见！")
            break

        else:
            print("无效选项，请重新选择")


# 主程序入口
if __name__ == "__main__":
    import sys

    # 处理命令行参数
    if len(sys.argv) > 1:
        # 命令行模式
        if sys.argv[1] == "--help" or sys.argv[1] == "-h":
            print("""
选择题答案处理工具 - 保持答案位置版

特点:
1. 提取答案插入到题目前面
2. 保持原答案行位置不变
3. 支持任意题目范围 (1-30, 1-46, 1-50等)
4. 支持多种题目格式 (1.题目, 1题目, 1 题目, 1)题目, 1:题目等)
5. 支持多种答案格式 (1-5ABCDA, 1-5 ABCDA, 1-5 A B C D A)
6. 支持答案跨越多行

用法:
  python script.py [选项] [文件/目录]

选项:
  -i, --input FILE     处理单个文件
  -o, --output FILE    指定输出文件（默认为 processed_原文件名）
  -b, --batch DIR      批量处理目录下的所有文件
  -p, --preview FILE   预览处理效果（不保存文件）
  -v, --validate FILE  验证文档结构
  --interactive        进入交互模式

示例:
  python script.py -i input.txt
  python script.py -p test.txt
  python script.py --interactive
            """)

        elif sys.argv[1] == "--interactive":
            interactive_mode()

        elif sys.argv[1] in ["-i", "--input"]:
            if len(sys.argv) > 2:
                input_file = sys.argv[2]
                output_file = None

                # 检查是否有输出文件参数
                for i, arg in enumerate(sys.argv):
                    if arg in ["-o", "--output"] and i + 1 < len(sys.argv):
                        output_file = sys.argv[i + 1]

                process_document_file(input_file, output_file)
            else:
                print("错误：请指定输入文件")

        elif sys.argv[1] in ["-p", "--preview"]:
            if len(sys.argv) > 2:
                preview_processing(sys.argv[2])
            else:
                print("错误：请指定要预览的文件")

        elif sys.argv[1] in ["-v", "--validate"]:
            if len(sys.argv) > 2:
                try:
                    with open(sys.argv[2], 'r', encoding='utf-8') as f:
                        text = f.read()
                except:
                    try:
                        with open(sys.argv[2], 'r', encoding='gbk') as f:
                            text = f.read()
                    except:
                        print("无法读取文件，请检查文件编码")
                        sys.exit(1)

                validate_document_structure(text)
            else:
                print("错误：请指定要验证的文件")

        else:
            # 如果没有匹配的参数，尝试直接处理第一个参数作为文件
            if os.path.exists(sys.argv[1]):
                process_document_file(sys.argv[1])
            else:
                print(f"错误：无法识别的参数或文件不存在")
                print("使用 --help 查看帮助信息")

    else:
        # 没有命令行参数，进入交互模式
        interactive_mode()