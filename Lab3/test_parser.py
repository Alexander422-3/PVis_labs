import requests
from bs4 import BeautifulSoup, Comment
import re
import time
import os

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
FALSE_POSITIVES = {'In', 'As', 'At', 'No', 'Be', 'He', 'Am', 'So'}


# ============================================================
# 1. ПОЛУЧЕНИЕ ССЫЛОК
# ============================================================

def get_element_urls():
    url = "https://en.wikipedia.org/wiki/Periodic_table"
    response = requests.get(url, headers=HEADERS)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, 'html.parser')

    links = {}
    for a in soup.find_all('a', href=True):
        href = a['href']
        if href.startswith('/wiki/'):
            full_url = "https://en.wikipedia.org" + href
        elif href.startswith('https://en.wikipedia.org/wiki/'):
            full_url = href
        else:
            continue

        tail = full_url.split('/wiki/', 1)[1]
        if ':' in tail:
            continue

        span = a.find('span', title=True)
        if not span:
            continue

        m = re.match(r'([A-Z][a-z]?)\s*,', span['title'])
        if not m:
            continue

        symbol = m.group(1)
        if len(symbol) != 2:
            continue

        links[symbol] = full_url
    return links


# ============================================================
# 2. ОЧИСТКА
# ============================================================

def clean_content(soup: BeautifulSoup) -> str:
    for sel in [
        '.mw-logo', '#p-logo',
        '#mw-panel', '#mw-navigation', '#mw-panel-toc', '#vector-toc',
        '#p-associated-pages', '#p-views', '#vector-variants-dropdown',
        '#p-lang-btn', '#vector-page-tools', '#vector-page-tools-dropdown',
        '#vector-appearance', '#siteSub', '#contentSub',
        '.mw-editsection', 'sup.reference',
        'table.infobox', '.infobox',
        'style', 'script',
    ]:
        for tag in soup.select(sel):
            tag.decompose()

    content = soup.find('div', {'id': 'mw-content-text'}) or soup
    STOP = ('see also', 'references', 'notes',
            'external links', 'further reading', 'bibliography')
    stop_tag = None
    for h in content.find_all(['h2', 'h3']):
        txt = h.get_text(' ', strip=True).lower()
        if any(txt.startswith(s) for s in STOP):
            stop_tag = h
            break

    parts = []
    for el in content.descendants:
        if el is stop_tag:
            break
        if isinstance(el, Comment):
            continue
        if getattr(el, 'name', None) in ('script', 'style'):
            continue
        if isinstance(el, str):
            parts.append(el)

    return ' '.join(parts)


# ============================================================
# 3. ПОДСЧЁТ
# ============================================================

def count_strict(text: str, symbol: str) -> int:
    pat = rf'(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])'
    return len(re.findall(pat, text))


def count_chemical(soup: BeautifulSoup, symbol: str) -> int:
    content = soup.find('div', {'id': 'mw-content-text'}) or soup
    pat = rf'(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])'
    cnt = 0
    for tag in content.find_all(['a', 'b', 'i', 'sub', 'sup']):
        cnt += len(re.findall(pat, tag.get_text(' ', strip=True)))
    return cnt


# ============================================================
# 4. ОБРАБОТКА ОДНОЙ СТРАНИЦЫ (для MPI и полного прогона)
# ============================================================

def process_page(symbol: str, url: str, all_symbols: list) -> tuple:
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, 'html.parser')

    raw_text = soup.get_text(' ', strip=True)
    clean_text = clean_content(soup)

    counts = {}
    for s in all_symbols:
        if s in FALSE_POSITIVES:
            counts[s] = count_chemical(soup, s)
        else:
            counts[s] = count_strict(clean_text, s)

    return symbol, url, counts[symbol], counts, len(raw_text), len(clean_text)


# ============================================================
# 5. ОТЛАДКА ОДНОГО ЭЛЕМЕНТА (Меню пункт 2)
# ============================================================

def debug_one_element(symbol: str, url: str):
    print(f"\nСкачиваем страницу: {url}")
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, 'html.parser')

    clean_text = clean_content(soup)

    # Сохраняем в файл
    filename = f"{symbol}_text.txt"
    with open(filename, "w", encoding="utf-8") as f:
        f.write(clean_text)

    # Ищем контексты символа
    pattern = re.compile(rf'(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])')
    matches = list(pattern.finditer(clean_text))

    print(f"\n✅ Текст сохранён в файл: {filename} ({len(clean_text)} символов)")
    print(f"✅ Вхождений символа '{symbol}' (count_strict): {len(matches)}\n")
    print("=" * 70)
    print(f"КОНТЕКСТЫ ВХОЖДЕНИЙ '{symbol}' (первые 20):")
    print("=" * 70)

    for i, m in enumerate(matches[:20], 1):
        start = max(0, m.start() - 50)
        end = min(len(clean_text), m.end() + 50)
        # Заменяем переносы строк для красивого вывода
        context = clean_text[start:end].replace('\n', ' ')
        print(f"{i:2d}. ...{context}...")

    if len(matches) > 20:
        print(f"\n... и ещё {len(matches) - 20} вхождений (см. файл {filename})")

    print("\nПроверьте контексты: если там формулы (NpO2, 237Np) — всё верно. "
          "Если мусор (Np. в конце предложения) — надо чинить.")


# ============================================================
# 6. ГЛАВНАЯ ПРОГРАММА С МЕНЮ
# ============================================================

def main():
    print("=" * 70)
    print("АНАЛИЗ УПОМИНАНИЙ ХИМИЧЕСКИХ ЭЛЕМЕНТОВ")
    print("=" * 70)
    print("1. Запустить полный анализ всех 104 элементов (последовательно)")
    print("2. Проверить один элемент (сохранить текст и показать контексты)")
    print("0. Выход")
    print("=" * 70)

    choice = input("Выберите действие (0/1/2): ").strip()

    if choice == '0':
        print("Выход.")
        return

    print("\nЗагружаем список элементов...")
    links = get_element_urls()
    all_symbols = sorted(links)
    print(f"Найдено: {len(links)} элементов с 2-буквенным символом.\n")

    if choice == '1':
        # --- Полный прогон ---
        all_results = []
        global_counts = {s: 0 for s in all_symbols}
        start = time.perf_counter()

        for idx, (sym, url) in enumerate(sorted(links.items()), 1):
            try:
                symbol, url, own, counts, raw_len, clean_len = process_page(sym, url, all_symbols)
                all_results.append((symbol, url, own, counts, raw_len, clean_len))
                for s, c in counts.items():
                    global_counts[s] += c

                if idx % 10 == 0 or idx == len(links):
                    print(f"  [{idx:3d}/{len(links)}] обработано, последний: {sym} (own={own})")
            except Exception as e:
                print(f"  ❌ ОШИБКА на {sym}: {e}")

        total_time = time.perf_counter() - start

        print("\n" + "=" * 70)
        print("ТОП-5 ЭЛЕМЕНТОВ ПО УПОМИНАНИЯМ СВОЕГО СИМВОЛА")
        print("=" * 70)
        own_ranking = sorted(all_results, key=lambda x: (-x[2], x[0]))
        for i, (sym, url, own, counts, rl, cl) in enumerate(own_ranking[:5], 1):
            print(f"  {i}. {sym:2s} ({url.split('/wiki/')[1]}): {own} вхождений")

        print("\n" + "=" * 70)
        print("ТОП-5 СИМВОЛОВ ПО СУММАРНЫМ УПОМИНАНИЯМ")
        print("=" * 70)
        global_ranking = sorted(global_counts.items(), key=lambda x: (-x[1], x[0]))
        for i, (sym, c) in enumerate(global_ranking[:5], 1):
            print(f"  {i}. {sym:2s}: {c} вхождений")

        print("\n" + "=" * 70)
        print(f"ОБЩЕЕ ВРЕМЯ (1 процесс): {total_time:.1f} с")
        print(f"Обработано страниц: {len(all_results)} из {len(links)}")
        print("=" * 70)

    elif choice == '2':
        # --- Проверка одного элемента ---
        sym = input("Введите символ элемента (например, Np, Eu, Ca): ").strip()
        # Делаем первую букву заглавной, вторую строчной (на случай ввода np)
        if len(sym) >= 2:
            sym = sym[0].upper() + sym[1].lower()

        if sym not in links:
            print(f"❌ Элемент '{sym}' не найден в списке 104 двухбуквенных!")
            print(f"Доступные элементы: {', '.join(all_symbols)}")
            return

        debug_one_element(sym, links[sym])
    else:
        print("Неверный выбор.")


if __name__ == "__main__":
    main()

# ============================================================
# ГОТОВО ГОТОВО ГОТОВОГОТОВОГОТОВОГОТОВОГОТОВОГОТОВО ГОТОВОГОТОВО
# ============================================================



# import requests
# from bs4 import BeautifulSoup, Comment, NavigableString
# import re
# import time
# from mpi4py import MPI
#
# HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
# FALSE_POSITIVES = {'In', 'As', 'At', 'No', 'Be', 'He', 'Am', 'So'}
#
#
# # 1. ПОЛУЧЕНИЕ ССЫЛОК
# def get_element_urls():
#     url = "https://en.wikipedia.org/wiki/Periodic_table"
#     response = requests.get(url, headers=HEADERS)
#     response.raise_for_status()
#     soup = BeautifulSoup(response.text, 'html.parser')
#
#     links = {}
#     for a in soup.find_all('a', href=True):
#         href = a['href']
#         if href.startswith('/wiki/'):
#             full_url = "https://en.wikipedia.org" + href
#         elif href.startswith('https://en.wikipedia.org/wiki/'):
#             full_url = href
#         else:
#             continue
#         tail = full_url.split('/wiki/', 1)[1]
#         if ':' in tail:
#             continue
#         span = a.find('span', title=True)
#         if not span:
#             continue
#         m = re.match(r'([A-Z][a-z]?)\s*,', span['title'])
#         if not m:
#             continue
#         symbol = m.group(1)
#         if len(symbol) != 2:
#             continue
#         links[symbol] = full_url
#     return links
#
#
# # 2. ОЧИСТКА
# def clean_content(soup: BeautifulSoup) -> str:
#     for sel in [
#         '.mw-logo', '#p-logo',
#         '#mw-panel', '#mw-navigation', '#mw-panel-toc', '#vector-toc',
#         '#p-associated-pages', '#p-views', '#vector-variants-dropdown',
#         '#p-lang-btn', '#vector-page-tools', '#vector-page-tools-dropdown',
#         '#vector-appearance', '#siteSub', '#contentSub',
#         '.mw-editsection', 'sup.reference',
#         'table.infobox', '.infobox',
#         'style', 'script',
#     ]:
#         for tag in soup.select(sel):
#             tag.decompose()
#
#     content = soup.find('div', {'id': 'mw-content-text'}) or soup
#     STOP = ('see also', 'references', 'notes',
#             'external links', 'further reading', 'bibliography')
#     stop_tag = None
#     for h in content.find_all(['h2', 'h3']):
#         txt = h.get_text(' ', strip=True).lower()
#         if any(txt.startswith(s) for s in STOP):
#             stop_tag = h
#             break
#
#     parts = []
#     for el in content.descendants:
#         if el is stop_tag:
#             break
#         if isinstance(el, Comment):
#             continue
#         if getattr(el, 'name', None) in ('script', 'style'):
#             continue
#         if isinstance(el, str):
#             parts.append(el)
#     return ' '.join(parts)
#
#
#
# # 3. ПОДСЧЁТ
# def count_strict(text: str, symbol: str) -> int:
#     # pat = rf'(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])'
#     pat = rf'(?<![A-Za-z]){re.escape(symbol)}'
#     return len(re.findall(pat, text))
#
#
# def count_chemical(soup: BeautifulSoup, symbol: str) -> int:
#     content = soup.find('div', {'id': 'mw-content-text'}) or soup
#     STOP = ('see also', 'references', 'notes',
#             'external links', 'further reading', 'bibliography')
#     stop_tag = None
#     for h in content.find_all(['h2', 'h3']):
#         txt = h.get_text(' ', strip=True).lower()
#         if any(txt.startswith(s) for s in STOP):
#             stop_tag = h
#             break
#
#     pat = re.compile(rf'(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])')
#     cnt = 0
#     for el in content.descendants:
#         if el is stop_tag:
#             break
#         if not isinstance(el, NavigableString):
#             continue
#         if isinstance(el, Comment):
#             continue
#         parent = el.parent
#         in_context = False
#         while parent is not None and parent is not content:
#             if parent.name in ('a', 'b', 'i', 'sub', 'sup'):
#                 in_context = True
#                 break
#             parent = parent.parent
#         if in_context:
#             cnt += len(pat.findall(str(el)))
#     return cnt
#
#
#
# # 4. ОБРАБОТКА СТРАНИЦЫ
# def process_page(symbol: str, url: str, all_symbols: list) -> tuple:
#     r = requests.get(url, headers=HEADERS, timeout=30)
#     r.raise_for_status()
#     soup = BeautifulSoup(r.text, 'html.parser')
#     raw_text = soup.get_text(' ', strip=True)
#     clean_text = clean_content(soup)
#
#     counts = {}
#     for s in all_symbols:
#         if s in FALSE_POSITIVES:
#             counts[s] = count_chemical(soup, s)
#         else:
#             counts[s] = count_strict(clean_text, s)
#     return symbol, url, counts[symbol], counts, len(raw_text), len(clean_text)
#
#
# # 5. ОТЛАДКА
# def debug_one_element(symbol: str, url: str):
#     print(f"\nСкачиваем страницу: {url}")
#     r = requests.get(url, headers=HEADERS, timeout=30)
#     r.raise_for_status()
#     soup = BeautifulSoup(r.text, 'html.parser')
#
#     clean_text = clean_content(soup)
#
#     filename = f"{symbol}_text.txt"
#     with open(filename, "w", encoding="utf-8") as f:
#         f.write(clean_text)
#
#     pat = re.compile(rf'(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])')
#     matches = list(pat.finditer(clean_text))
#
#     print(f"\n✅ Текст сохранён в файл: {filename} ({len(clean_text)} символов)")
#     print(f"✅ Вхождений символа '{symbol}' (без формул): {len(matches)}\n")
#     print("=" * 70)
#     print(f"КОНТЕКСТЫ ВХОЖДЕНИЙ '{symbol}' (первые 20):")
#     print("=" * 70)
#
#     for i, m in enumerate(matches[:20], 1):
#         start = max(0, m.start() - 50)
#         end = min(len(clean_text), m.end() + 50)
#         context = clean_text[start:end].replace('\n', ' ')
#         print(f"{i:2d}. ...{context}...")
#
#     if len(matches) > 20:
#         print(f"\n... и ещё {len(matches) - 20} вхождений (см. файл {filename})")
#
#
#
# # 6. ЛОГИКА MPI
# def run_mpi():
#     comm = MPI.COMM_WORLD
#     rank = comm.Get_rank()
#     size = comm.Get_size()
#
#     if rank == 0:
#         links = get_element_urls()
#         all_symbols = sorted(links)
#     else:
#         links = None
#         all_symbols = None
#
#     all_symbols = comm.bcast(all_symbols, root=0)
#
#     if rank == 0:
#         tasks = sorted(links.items())
#         chunks = [tasks[i::size] for i in range(size)]
#     else:
#         chunks = None
#     my_chunk = comm.scatter(chunks, root=0)
#
#     comm.Barrier()
#     t_start = time.perf_counter()
#
#     my_results = []
#     for sym, url in my_chunk:
#         try:
#             result = process_page(sym, url, all_symbols)
#             my_results.append(result)
#         except Exception as e:
#             print(f"  [rank {rank}] ERROR on {sym}: {e}", flush=True)
#
#     comm.Barrier()
#     t_local = time.perf_counter() - t_start
#
#     all_results = comm.gather((my_results, t_local), root=0)
#
#     if rank == 0:
#         flat_results = []
#         max_t = 0.0
#         for chunk_results, t in all_results:
#             flat_results.extend(chunk_results)
#             max_t = max(max_t, t)
#
#         print("\n" + "=" * 70)
#         print("TOP-5 ELEMENTS BY OWN SYMBOL MENTIONS")
#         print("=" * 70)
#         own_ranking = sorted(flat_results, key=lambda x: (-x[2], x[0]))
#         for i, (sym, url, own, counts, rl, cl) in enumerate(own_ranking[:5], 1):
#             print(f"  {i}. {sym:2s} ({url.split('/wiki/')[1]}): {own} mentions")
#
#         global_counts = {s: 0 for s in all_symbols}
#         for sym, url, own, counts, rl, cl in flat_results:
#             for s, c in counts.items():
#                 global_counts[s] += c
#
#         print("\n" + "=" * 70)
#         print("TOP-5 SYMBOLS BY TOTAL MENTIONS")
#         print("=" * 70)
#         global_ranking = sorted(global_counts.items(), key=lambda x: (-x[1], x[0]))
#         for i, (sym, c) in enumerate(global_ranking[:5], 1):
#             print(f"  {i}. {sym:2s}: {c} mentions")
#
#         print("\n" + "=" * 70)
#         print(f"TOTAL TIME ({size} processes): {max_t:.1f} s")
#         print("=" * 70)
#
#
# # 7. ГЛАВНОЕ МЕНЮ
# def main():
#     comm = MPI.COMM_WORLD
#     rank = comm.Get_rank()
#     size = comm.Get_size()
#
#     # Если запущен 1 процесс (обычный питон), показываем меню
#     if size == 1:
#         print("=" * 70)
#         print("АНАЛИЗ УПОМИНАНИЙ (СТРОГИЙ: только изолированные символы)")
#         print("=" * 70)
#         print("1. Полный анализ (1 процесс)")
#         print("2. Проверить один элемент")
#         print("3. MPI Анализ (если выберите этот пункт, нужно перезапустить через mpiexec)")
#         print("0. Выход")
#         print("=" * 70)
#
#         choice = input("Выберите действие (0/1/2/3): ").strip()
#
#         if choice == '0':
#             return
#
#         if choice == '3':
#             print("\n[!] Вы выбрали MPI, но сейчас запущен только 1 процесс.")
#             print("Чтобы запустить MPI, откройте терминал и введите:")
#             print("mpiexec -n 2 python main_mpi.py (или -n 3, -n 6)")
#             return
#
#         print("\nЗагружаем список элементов...")
#         links = get_element_urls()
#         all_symbols = sorted(links)
#         print(f"Найдено: {len(links)} элементов.\n")
#
#         if choice == '1':
#             all_results = []
#             global_counts = {s: 0 for s in all_symbols}
#             start = time.perf_counter()
#
#             for idx, (sym, url) in enumerate(sorted(links.items()), 1):
#                 try:
#                     symbol, url, own, counts, raw_len, clean_len = process_page(sym, url, all_symbols)
#                     all_results.append((symbol, url, own, counts, raw_len, clean_len))
#                     for s, c in counts.items():
#                         global_counts[s] += c
#                     if idx % 10 == 0 or idx == len(links):
#                         print(f"  [{idx:3d}/{len(links)}] обработано, последний: {sym} (own={own})")
#                 except Exception as e:
#                     print(f"  ❌ ОШИБКА на {sym}: {e}")
#
#             total_time = time.perf_counter() - start
#
#             print("\n" + "=" * 70)
#             print("ТОП-5 ЭЛЕМЕНТОВ ПО УПОМИНАНИЯМ СВОЕГО СИМВОЛА")
#             print("=" * 70)
#             own_ranking = sorted(all_results, key=lambda x: (-x[2], x[0]))
#             for i, (sym, url, own, counts, rl, cl) in enumerate(own_ranking[:5], 1):
#                 print(f"  {i}. {sym:2s} ({url.split('/wiki/')[1]}): {own} вхождений")
#
#             print("\n" + "=" * 70)
#             print("ТОП-5 СИМВОЛОВ ПО СУММАРНЫМ УПОМИНАНИЯМ")
#             print("=" * 70)
#             global_ranking = sorted(global_counts.items(), key=lambda x: (-x[1], x[0]))
#             for i, (sym, c) in enumerate(global_ranking[:5], 1):
#                 print(f"  {i}. {sym:2s}: {c} вхождений")
#
#             print("\n" + "=" * 70)
#             print(f"ОБЩЕЕ ВРЕМЯ: {total_time:.1f} с")
#             print("=" * 70)
#
#         elif choice == '2':
#             sym = input("Введите символ (например, Pa, Cm, Np): ").strip()
#             if len(sym) >= 2:
#                 sym = sym[0].upper() + sym[1:].lower()
#             if sym not in links:
#                 print(f"❌ '{sym}' не найден. Доступные: {', '.join(all_symbols)}")
#                 return
#             debug_one_element(sym, links[sym])
#
#     # Если запущен mpiexec -n 2, 3 или 6 процессов — сразу в MPI
#     else:
#         run_mpi()
#
#
# if __name__ == "__main__":
#     main()




# import requests
# from bs4 import BeautifulSoup, Comment, NavigableString
# import re
# import time
#
#
# HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
# FALSE_POSITIVES = {'In', 'As', 'At', 'No', 'Be', 'He', 'Am', 'So'}
#
#
# # ============================================================
# # 1. ПОЛУЧЕНИЕ ССЫЛОК
# # ============================================================
#
# def get_element_urls():
#     url = "https://en.wikipedia.org/wiki/Periodic_table"
#     response = requests.get(url, headers=HEADERS)
#     response.raise_for_status()
#     soup = BeautifulSoup(response.text, 'html.parser')
#
#     links = {}
#     for a in soup.find_all('a', href=True):
#         href = a['href']
#         if href.startswith('/wiki/'):
#             full_url = "https://en.wikipedia.org" + href
#         elif href.startswith('https://en.wikipedia.org/wiki/'):
#             full_url = href
#         else:
#             continue
#         tail = full_url.split('/wiki/', 1)[1]
#         if ':' in tail:
#             continue
#         span = a.find('span', title=True)
#         if not span:
#             continue
#         m = re.match(r'([A-Z][a-z]?)\s*,', span['title'])
#         if not m:
#             continue
#         symbol = m.group(1)
#         if len(symbol) != 2:
#             continue
#         links[symbol] = full_url
#     return links
#
#
# # ============================================================
# # 2. ОЧИСТКА
# # ============================================================
#
# def clean_content(soup: BeautifulSoup) -> str:
#     for sel in [
#         '.mw-logo', '#p-logo',
#         '#mw-panel', '#mw-navigation', '#mw-panel-toc', '#vector-toc',
#         '#p-associated-pages', '#p-views', '#vector-variants-dropdown',
#         '#p-lang-btn', '#vector-page-tools', '#vector-page-tools-dropdown',
#         '#vector-appearance', '#siteSub', '#contentSub',
#         '.mw-editsection', 'sup.reference',
#         'table.infobox', '.infobox',
#         'style', 'script',
#     ]:
#         for tag in soup.select(sel):
#             tag.decompose()
#
#     content = soup.find('div', {'id': 'mw-content-text'}) or soup
#     STOP = ('see also', 'references', 'notes',
#             'external links', 'further reading', 'bibliography')
#     stop_tag = None
#     for h in content.find_all(['h2', 'h3']):
#         txt = h.get_text(' ', strip=True).lower()
#         if any(txt.startswith(s) for s in STOP):
#             stop_tag = h
#             break
#
#     parts = []
#     for el in content.descendants:
#         if el is stop_tag:
#             break
#         if isinstance(el, Comment):
#             continue
#         if getattr(el, 'name', None) in ('script', 'style'):
#             continue
#         if isinstance(el, str):
#             parts.append(el)
#     return ' '.join(parts)
#
#
# # ============================================================
# # 3. ПОДСЧЁТ (СТРОГО, БЕЗ ФОРМУЛ)
# # ============================================================
#
# def count_strict(text: str, symbol: str) -> int:
#     """
#     Строгий счёт: символ должен быть изолирован (пробел, скобка, цифра, знак).
#     Формулы (ZnO, NaCl) НЕ считаются.
#     """
#     # (?<![A-Za-z]) — перед символом не буква
#     # (?![A-Za-z])  — после символа не буква
#     pat = rf'(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])'
#     return len(re.findall(pat, text))
#
#
# def count_chemical(soup: BeautifulSoup, symbol: str) -> int:
#     """
#     Счёт только в химическом контексте (ссылки, <b>, <i>, <sub>, <sup>).
#     Идёт по текстовым узлам, останавливается на stop_tag.
#     Без двойного подсчёта и с обрезкой References.
#     """
#     content = soup.find('div', {'id': 'mw-content-text'}) or soup
#     STOP = ('see also', 'references', 'notes',
#             'external links', 'further reading', 'bibliography')
#     stop_tag = None
#     for h in content.find_all(['h2', 'h3']):
#         txt = h.get_text(' ', strip=True).lower()
#         if any(txt.startswith(s) for s in STOP):
#             stop_tag = h
#             break
#
#     pat = re.compile(rf'(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])')
#     cnt = 0
#
#     for el in content.descendants:
#         if el is stop_tag:
#             break
#         if not isinstance(el, NavigableString):
#             continue
#         if isinstance(el, Comment):
#             continue
#
#         # Проверяем, лежит ли текстовый узел внутри a/b/i/sub/sup
#         parent = el.parent
#         in_context = False
#         while parent is not None and parent is not content:
#             if parent.name in ('a', 'b', 'i', 'sub', 'sup'):
#                 in_context = True
#                 break
#             parent = parent.parent
#
#         if in_context:
#             cnt += len(pat.findall(str(el)))
#
#     return cnt
#
#
# # ============================================================
# # 4. ОБРАБОТКА СТРАНИЦЫ
# # ============================================================
#
# def process_page(symbol: str, url: str, all_symbols: list) -> tuple:
#     r = requests.get(url, headers=HEADERS, timeout=30)
#     r.raise_for_status()
#     soup = BeautifulSoup(r.text, 'html.parser')
#     raw_text = soup.get_text(' ', strip=True)
#     clean_text = clean_content(soup)
#
#     counts = {}
#     for s in all_symbols:
#         if s in FALSE_POSITIVES:
#             counts[s] = count_chemical(soup, s)
#         else:
#             counts[s] = count_strict(clean_text, s)
#     return symbol, url, counts[symbol], counts, len(raw_text), len(clean_text)
#
#
# # ============================================================
# # 5. ОТЛАДКА ОДНОГО ЭЛЕМЕНТА
# # ============================================================
#
# def debug_one_element(symbol: str, url: str):
#     print(f"\nСкачиваем страницу: {url}")
#     r = requests.get(url, headers=HEADERS, timeout=30)
#     r.raise_for_status()
#     soup = BeautifulSoup(r.text, 'html.parser')
#
#     clean_text = clean_content(soup)
#
#     filename = f"{symbol}_text.txt"
#     with open(filename, "w", encoding="utf-8") as f:
#         f.write(clean_text)
#
#     pat = re.compile(rf'(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])')
#     matches = list(pat.finditer(clean_text))
#
#     print(f"\n✅ Текст сохранён в файл: {filename} ({len(clean_text)} символов)")
#     print(f"✅ Вхождений символа '{symbol}' (без формул): {len(matches)}\n")
#     print("=" * 70)
#     print(f"КОНТЕКСТЫ ВХОЖДЕНИЙ '{symbol}' (первые 20):")
#     print("=" * 70)
#
#     for i, m in enumerate(matches[:20], 1):
#         start = max(0, m.start() - 50)
#         end = min(len(clean_text), m.end() + 50)
#         context = clean_text[start:end].replace('\n', ' ')
#         print(f"{i:2d}. ...{context}...")
#
#     if len(matches) > 20:
#         print(f"\n... и ещё {len(matches) - 20} вхождений (см. файл {filename})")
#
#
# # ============================================================
# # 6. МЕНЮ
# # ============================================================
#
# def main():
#     print("=" * 70)
#     print("АНАЛИЗ УПОМИНАНИЙ (СТРОГИЙ: только изолированные символы)")
#     print("=" * 70)
#     print("1. Полный анализ всех 104 элементов")
#     print("2. Проверить один элемент (сохранить текст и показать контексты)")
#     print("0. Выход")
#     print("=" * 70)
#
#     choice = input("Выберите действие (0/1/2): ").strip()
#
#     if choice == '0':
#         return
#
#     print("\nЗагружаем список элементов...")
#     links = get_element_urls()
#     all_symbols = sorted(links)
#     print(f"Найдено: {len(links)} элементов.\n")
#
#     if choice == '1':
#         all_results = []
#         global_counts = {s: 0 for s in all_symbols}
#         start = time.perf_counter()
#
#         for idx, (sym, url) in enumerate(sorted(links.items()), 1):
#             try:
#                 symbol, url, own, counts, raw_len, clean_len = process_page(sym, url, all_symbols)
#                 all_results.append((symbol, url, own, counts, raw_len, clean_len))
#                 for s, c in counts.items():
#                     global_counts[s] += c
#                 if idx % 10 == 0 or idx == len(links):
#                     print(f"  [{idx:3d}/{len(links)}] обработано, последний: {sym} (own={own})")
#             except Exception as e:
#                 print(f"  ❌ ОШИБКА на {sym}: {e}")
#
#         total_time = time.perf_counter() - start
#
#         print("\n" + "=" * 70)
#         print("ТОП-5 ЭЛЕМЕНТОВ ПО УПОМИНАНИЯМ СВОЕГО СИМВОЛА")
#         print("=" * 70)
#         own_ranking = sorted(all_results, key=lambda x: (-x[2], x[0]))
#         for i, (sym, url, own, counts, rl, cl) in enumerate(own_ranking[:5], 1):
#             print(f"  {i}. {sym:2s} ({url.split('/wiki/')[1]}): {own} вхождений")
#
#         print("\n" + "=" * 70)
#         print("ТОП-5 СИМВОЛОВ ПО СУММАРНЫМ УПОМИНАНИЯМ")
#         print("=" * 70)
#         global_ranking = sorted(global_counts.items(), key=lambda x: (-x[1], x[0]))
#         for i, (sym, c) in enumerate(global_ranking[:5], 1):
#             print(f"  {i}. {sym:2s}: {c} вхождений")
#
#         print("\n" + "=" * 70)
#         print(f"ОБЩЕЕ ВРЕМЯ: {total_time:.1f} с")
#         print("=" * 70)
#
#     elif choice == '2':
#         sym = input("Введите символ (например, Pa, Cm, Np): ").strip()
#         if len(sym) >= 2:
#             sym = sym[0].upper() + sym[1:].lower()
#         if sym not in links:
#             print(f"❌ '{sym}' не найден. Доступные: {', '.join(all_symbols)}")
#             return
#         debug_one_element(sym, links[sym])
#
#
# if __name__ == "__main__":
#     main()