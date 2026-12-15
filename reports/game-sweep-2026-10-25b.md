# Проход 3: новые инструменты, 359 защищённых входов и проверка «функциональность, а не UI» — 25 октября 2026

Продолжение [второго прохода](game-sweep-2026-10-28.md). Задача была двойная: найти новые инструменты деобфускации и **не выдавать за восстановление то, где выжил только интерфейс**. Каталог [`catalog/`](../catalog/README.md) **не менялся: 67 = 32 + 35 `(src)`**. Ни у одного входа нет лицензии, разрешающей перераспространение; Pastefy/API выдачи не использовались, Roblox не запускался.

## Главное: замечание про «UI вместо функциональности» подтвердилось на VolleyBomb

Единственный крупный Luraph 14.9-вход был разобран инструментом caomod до 296 строк чистого Lua, и это выглядело успехом. Проверка показала обратное.

| Поле | Значение |
| --- | --- |
| Вход | VolleyBomb (`luraph` 14.9), из свежих клонов |
| Инструмент | [`caomod2077/Deobfuscator-Luraph-V15`](https://github.com/caomod2077/Deobfuscator-Luraph-V15) (MIT), детект `luraph_v14` **1.00** |
| Полный devirt | **отвергнут самим инструментом** — «still Luraph VM/bootstrap scaffolding» |
| Результат | `work/out/volleybomb.lua`, 296 строк; `luau-compile --text` **OK**, Lua 5.1 `loadfile` **OK** |
| Что внутри | Fluent-окно «Volley Bomb» (автор «TORA ISME»), 4 обработчика `OnChanged`, из них **3 пустых** — только `_G.AutoSpike = arg`, `_G.Ball = arg5`, `_G.BallTrajectory = arg7` |
| Настоящая логика | **отсутствует.** Упоминаются `Net:FindFirstChild("RE/HitBall")`, `require(Modules.Ball)`, тогглы `AutoSpike`/`ToBallSpot`/`BallTrajectory`, создаются части `ArcSegment_1..19` — но **ни одного** `FireServer`/`InvokeServer` и ни одного потребителя этих глобальных флагов |

Почему так: devirt-дамп на 12 986 строк содержит **324 заглушки** `luraph_runtimeN` с телом `error("Luraph runtime function, not devirtualized")` и заканчивается `error("devirt: numeric for with symbolic bounds (at 0:4608)")`. Ни `AutoSpike`, ни `HitBall`, ни `ArcSegment` в нём не встречаются — то есть поднят каркас интерпретатора, а тела защищённых функций остались зашифрованными. Файл **не опубликован** и функциональным не считается.

Чтобы это ловилось машиной, а не глазом, добавлен [`scripts/check_recovery_completeness.py`](../scripts/check_recovery_completeness.py): считает UI- и функциональные операторы, число обработчиков и **пустых** обработчиков, маркеры каркаса (`luraph_runtimeN`, `devirt:`, `LPH_*`), и выдаёт вердикт `functional_present` / `ui_with_hollow_handlers` / `ui_only` / `scaffolding_only`. На VolleyBomb он даёт ровно то, что написано выше:

```
ui_with_hollow_handlers        296    17    14        4      3  volleybomb.lua
scaffolding_only             12986     0     3        0      0  volleybomb.lua.devirt.luau
```

## Декоды, которые прошли проверку функциональности

**MoonSec V2 — 13/13** (инструмент `neosnappp/moonsec-v2-deobfuscator`, статический). Все 13 компилируются `luau-compile --text` без ошибок, во всех (кроме одного) есть реальные вызовы remotes:

| Выход | Строк | `FireServer` / `InvokeServer` | `PlaceId` |
| --- | --- | --- | --- |
| `v2_mm2GhostHub.lua` | 7 356 | 15 / 20 | 10 проверок |
| `v2_ClickerMadnessTrixHub.lua` | 4 256 | 196 / 6 | — |
| `v2_DaHoodTheWare.lua` | 2 333 | 2 / 0 | 1 |
| `v2_PetSimulatorXV2.lua` | 2 191 | 3 / 0 | — |
| `v2_petSimulatorXEquipV2.lua` | 1 440 | 1 / 0 | — |
| `v2_RobloxProLeagueTrixhub.lua` | 1 112 | 35 / 0 | — |
| `v2_infiniteRobuxEgg.lua` | 705 | 3 / 0 | — |
| `v2_HugeCatsObfuscated.lua` | 374 | 1 / 0 | — |
| `v2_AnimeSlashingSimulatorDieHub.lua` | 326 | 2 / 1 | — |
| `v2_ClickerMadnessEasterUpdate.lua` | 269 | 3 / 0 | — |
| `v2_EZPETS_BYPASS.lua` | 136 | 0 / 0 | — (обвязка обхода, см. ниже) |
| `v2_VansWorlGetAll_Items.lua` | 106 | 0 / 1 | — |
| `v2_DoloTonightConcertEvent.lua` | 103 | 1 / 0 | — |

**WAD v1.0.0 — 17/17** (закреплённый `pdeobf.js`, `prostone4/...@6ee3291e`), 43–815 строк. Ни в одном нет `FireServer`/`InvokeServer`: это ESP, HUD/детекторы, FPS-бустеры и загрузчики. Три из них (`wad_SD_hub_V2_released`, `wad_obfuscated_script-1750669055592`, `wad_SD_Hub_version_1-5`) — `loader_only`, то есть после снятия защиты остаётся загрузчик, а не игра; один тянет код с `pastefy.app` и по правилам каталога непубликуем.

## Что не получилось (явно)

- **MoonSec V3 — 323 входа, 0 декодов.** Ни один инструмент из найденных V3 не берёт: лифтер V2 на V3 выдаёт только каркас с зашифрованными блоками, а сами файлы в репозиториях — мёртвые стабы. Это по-прежнему главный нерешённый пласт (90 % всех найденных входов).
- **Luraph 13.4.5 / 13.4.4 / 12.3** — не разобраны. `pesfuscator r3e` распознаёт только `luraph_v15` (на этих входах `generic 0.00`), caomod рассчитан на 14.x.
- **Umbra (1) и IronBrew (1)** — не тронуты, рабочих инструментов нет.
- **VolleyBomb** — см. выше: UI без логики, не публикуется.
- **`v2_EZPETS_BYPASS`** — 136 строк, ни одного remote: это обвязка обхода проверки, а не игровой код; в каталог не идёт.
- **Два v2-хаба грузят код с `pastebin.com`** (`v2_mm2GhostHub`, `v2_RobloxProLeagueTrixhub`) — по правилу «никаких paste-хостов» они непубликуемы, даже если непубликованные части внутри легитимны.
- **`luau-compile` проходит у всех 13 v2-выходов, всех 17 WAD-выходов и у VolleyBomb**, но у крупных devirt-дампов упирается в лимит Luau «200 регистров» — это ограничение компилятора на кадр, не ошибка декодера; вручную не правили.

Итог по классификации [`scripts/check_decoder_output.py`](../scripts/check_decoder_output.py): `game_code` — только 2 из 30 проверенных файлов, оба с paste-хостом внутри; остальные — `unclassified`/`ui_library`/`loader_only`. Поэтому **ни один новый файл не добавлен в каталог**. Единственный внешне «полный» результат этого прохода (VolleyBomb) как раз и оказался тем случаем, о котором было предупреждение.

## Новые инструменты

| Инструмент | Лицензия | Вердикт |
| --- | --- | --- |
| [`zxcintelXdjpiska/Luraph-Deobfuscator-15.1-15.2`](https://github.com/zxcintelXdjpiska/Luraph-Deobfuscator-15.1-15.2) («PESFUSCATOR r3e») | нет | новый, но детектит **только** v15; харнесс — Windows `.exe` (`pes-parser/runner/vector`), на Linux непригоден как есть ⇒ только упоминание |
| [`caomod2077/Deobfuscator-Luraph-V15`](https://github.com/caomod2077/Deobfuscator-Luraph-V15) | MIT | остаётся лучшим для 14.x: детект 1.00 на 14.9, полный лифт отклоняет, но трасса по атрибуции полезной нагрузки работает |
| [`baiyanscript/Prometheuss`](https://github.com/baiyanscript/Prometheuss) | NOASSERTION | клон сделан, на входах не проверялся |
| [`Nonition/Luraph14-7-15-1`](https://github.com/Nonition/Luraph14-7-15-1), [`fqvisqfgiewyuf43fyyufr/luraph-v15-deobf-open-source`](https://github.com/fqvisqfgiewyuf43fyyufr/luraph-v15-deobf-open-source) | нет | пропущены: тот же движок, что у caomod |
| `neosnappp/moonsec-v2-deobfuscator` | нет | единственный рабочий на V2, 13/13 |
| `prostone4/Prometheus-Deobfuscator@6ee3291e` (`pdeobf.js`) | — | закреплён, WAD 17/17 |
| Luau 0.744 `luau`/`luau-compile`/`luau-ast`, Lua 5.1.1 | MIT | собраны локально для проверки компиляции |

## Проверки

`python3 -m unittest discover -s tests` → **135 тестов, OK** (2 skip; добавлено 5 на новый аудит полноты). `verify_results.py` → 67 файлов, `verify_sources.py` → 46 архивов, `node --test tests/test_psu_fixed_calls.mjs` → OK, `git diff --check` → чисто. Компиляция: все 13 v2-выходов, все 17 WAD-выходов (висячих `goto` нет) и VolleyBomb — `luau-compile --text` OK.

Ограничения прежние: ничего не исполнялось в Roblox, эквивалентность исходникам не доказана, ключей и обхода проверок не было.

## Проход 4 (продолжение, тот же день): IronBrew/AztupBrew и починка PSU-декодов

После отчёта выше работа продолжилась по трём направлениям: новый инструмент для IronBrew, ремонт выходов PSU и ещё одна попытка по Luraph 13.x.

### IronBrew2 / AztupBrew 2.7.2 — новый рабочий распаковщик

[`scripts/ironbrew_unpack.py`](../scripts/ironbrew_unpack.py) (+11 тестов) снимает защиту статически, без запуска входа: находит base-36 поток, повторяет LZ77 самого VM (256 начальных символов, back-reference-окно), подбирает XOR-ключ (в этом образце 67) и разбирает пул строк Lua 5.1.

| Поле | Значение |
| --- | --- |
| Вход | `TrixAde/scripts` → `BgsAztupBrewScript.lua`, 175 422 Б, шапка `AztupBrew(Fork of IronBrew2): obfuscation; Version 2.7.2` |
| Поток | 21 520 символов base-36 → 22 168 байт после LZ77 → XOR 67 |
| Пул строк | **178** уникальных констант; заголовок чанка форк срезает |
| Что внутри | игровой хаб «The Lab»/Egg-фарм: `NetworkRemoteEvent`/`NetworkRemoteFunction`, `HatchEgg`, `MultiHatchEgg`, `PurchaseEgg`, `BrewPotion`, `ClaimPotion`, `SpinToWin`, `ClaimDailyReward`, `ClaimShardQuestReward`, `CollectGroupReward`, `BuyMerchantItem`, `Auto Quest`, `Auto Bubble Blow`, `Auto Calendar`, `Unlock Islands`, `Teleport`, UI-библиотека **FinityUI**, подпись `Fake#5860`, Discord `discord.gg/RPJf2FR6U8` |
| Вердикт | **не публикуется**: в теле `loadstring(game:HttpGet("https://pastebin.com/raw/y4eeFHp0"))` — код грузится с paste-хоста, что правило каталога запрещает |

Это первый случай, когда IronBrew2-семейство поддалось полностью: раньше (`ironbrew` в общем списке, `BgsAztupBrewScript`) вход числился «инструмента нет».

### PSU 4.0 — 20 декодов, из них 4 компилировались; теперь 20

Закреплённый `prostone4/Prometheus-Deobfuscator` снимает PSU 4.0 (`This file was obfuscated using PSU Obfuscator 4.0.A`) до читаемого Lua: 20 файлов, 848–5679 строк. Но **16 из 20 не компилировались**: лифтер печатает инструкции, идущие в байткоде *после* `return`, а в Lua `return` обязан закрывать блок.

[`scripts/psu_prune_dead_returns.py`](../scripts/psu_prune_dead_returns.py) (+7 тестов) удаляет ровно эти недостижимые операторы: находит каждый `return` (включая перенесённые на несколько строк вызовы вида `return v38(` … `)`) и вырезает строки до конца блока, не трогая структуру.

| Метрика | До | После |
| --- | --- | --- |
| Компилируются `loadfile` (Lua 5.1) | 4 из 20 | **20 из 20** |
| Пример | `NeonHub.lua:929: 'end' expected` | 3 626 удалённых недостижимых строк, файл компилируется |

Оговорка, важная для честности: содержимое этих файлов — **не игровая логика**. Пул строк PSU-защиты забит вставками автора обфускатора («Luraph is now down…», «Perth was here impossible ikr» и т. п.), а сами имена собираются посимвольно (`"Get" .. p1[v1] .. "Service"`). После починки файлы **читаемы и разбираемы**, но ни одного `FireServer` ни в одном из 20 нет — это интерпретатор PSU-VM и её константы, а не восстановленный чит. В каталог не идут.

### Luraph 13.4.4 — по-прежнему нет

`DaHoodFocus.lua` (99 031 Б, шапка `Luraph Obfuscator v13.4.4`) не детектится caomod (`generic 0.00`) и не ломается как 14.x. Хвост файла — один литерал `"LPH>…"` (71 552 символа, алфавит `0-9A-FA-F`+`H`), т. е. поток из двух hex-полубайт на байт с «17-й цифрой» `H`. Прогон через трассер даёт 5 018 пар `bit.bxor(x, k)`, сгруппированных по 4 (1 254 слова), но ни XOR пары, ни дельта, ни раскрытие `H` в nibble не дают ни читаемого текста, ни сигнатуры `Lua`: поток зашифрован сильнее, чем в 14.9. **13.4.5, 12.3 и Umbra остаются неразобранными.**

### Прочее из этого прохода

- MoonSec V3 (323 входа): лифтер V2 по-прежнему выдаёт 5 589 строк каркаса с зашифрованным пулом (14 таблиц base-36, декодер исполняется только внутри VM) — 0 читаемых имён.
- 26 PSU, 17 WAD, 13 MoonSec V2, 4 Luraph, 1 IronBrew — распределение защищённых входов в новых клонах (`work/index.json`).

Итог каталога не изменился: **67 = 32 + 35 `(src)`** — ни у одного нового входа нет лицензии, а IronBrew-выход вдобавок грузит код с pastebin.
