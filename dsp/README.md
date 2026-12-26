# Сборка DSP

Все команды выполняются в этом каталоге. Файлы `rebuilt.bin`, `*.visa`, `*.lst`, `entry.txt` являются результатами сборки и игнорируются.

## Зависимости

- Python 3.10+.
- **Симулятор и общий инструментарий SHARC.** Это внешние проекты; склонируйте их в `../vendor/` с пинованными коммитами:

```sh
git clone https://github.com/labeth/open-sharc-sim.git ../vendor/open-sharc-sim
git -C ../vendor/open-sharc-sim checkout 21f9ec6ec5e7acc8e500daea01cc4d5ca5d6cca7
git clone https://github.com/labeth/open-sharc-toolchain.git ../vendor/open-sharc-toolchain
git -C ../vendor/open-sharc-toolchain checkout dd6fc00e37c9ca01860d6cd904a11719115b3b99
```

- `../stock.bin` — неизменённый дамп **вашей** U13 из резервной копии (524 288 байт, физический порядок SPI). Публично не распространяется. SHA-256 `ef48fb492ef2583d063277239951e042b3a9315ef0144c20a0ebeedc178fc58b`. Нужен только для локальной сборки.
- Python-модули для независимого разбора кода: `pip install pypcode`. NumPy нужен для сигнальных проверок. В минимальном окружении поставьте `numpy` и `pypcode`.

## Воспроизведение Lab13

```sh
python lab13.py
cmp rebuilt.bin ../firmware/Mooer-Pitch-Step-Dual-Octave-v1.0-U13.bin
```

    lab11 1472 parcels
    integrated 1380 parcels
    simulation only de4e49ea0229ffda2d9ae9adc8dc1af578771cf4803f242b5a155fb25d6ea277
    f1aa7a2b00933c0f2ef9cf20670ac0563017868888baa2d8749fb1358407f4ba

`base02.delta`, `base04.delta`, `base09.delta` — компактные истории промежуточных модификаций относительно штатного образа: сначала байт от SHA-256 верифицируется на штатном дампе, затем отличия вносятся поверх. Lab13 использует:
1. `assemble.py` + `integrate.py` → Lab11 (FFT 2048 через штатную 1024 VISA и коррекция ×4).
2. `lab13.py` → возвращает заводской UP и штатный DOWN, а S&U направляет в пересобранный обработчик и отдельную таблицу +24.

## Проверка в модели

```sh
cargo build --offline --locked --release
LAB13_SIM="$PWD/target/release/lab11" python test_dual.py
```

Тест моделирует выбор режима, фильтр хода, флаги готовности анализа и цикл из 128 отсчётов. Сравнивает UP и заводские DOWN/SWITCH побитово и проверяет S&U на аккордах и при ходе педали. **Симулятор не заменяет измерение платы.** Модель DSP — ADSP-2146x; реальный ADSP-21478, прерывания и АЦП/ЦАП проверяются на педали.

`lab13-results.log` — журнал прогона Lab13 на модели. В нём встречается сравнение с Lab12: это предыдущий установленный образ, сохранённый в истории. Источник картинок и иллюстраций: собственные диаграммы из `../docs/`.
