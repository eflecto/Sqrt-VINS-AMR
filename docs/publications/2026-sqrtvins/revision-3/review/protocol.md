# Протокол внутренней проверки третьей редакции

23 ноября 2026 года три новых рецензента получили русские рукописи для ИТ-Стандарт и МНН, каталоги первичных данных и разные задания. Каждый начал с пустой историей чата. До выдачи своего заключения каждый работал отдельно. Предыдущие рецензии и голосования были исключены из заданий. Публикационные решения принимает автор.

| Проверка | Применённое руководство | Критерий |
|---|---|---|
| Численный шаг | [K-Dense Scientific Critical Thinking, v1.5](https://github.com/K-Dense-AI/scientific-agent-skills/blob/c21d13b3cc2894680229ba9959a53281acb9200e/skills/scientific-critical-thinking/SKILL.md) и [Higham, Testing Linear Algebra Software](https://nhigham.com/wp-content/uploads/2023/10/high97t.pdf) | Повторно вычислить спектр и ошибку поправки из сохранённых матриц, проверить эталон, точность формирования матрицы и переход обратно в FP32. |
| Траектории и время | [K-Dense Statistical Analysis, v2.0](https://github.com/K-Dense-AI/scientific-agent-skills/blob/c21d13b3cc2894680229ba9959a53281acb9200e/skills/statistical-analysis/SKILL.md), [UZH RPG](https://github.com/uzh-rpg/rpg_trajectory_evaluation/tree/8c8ceec55c5c5094a6494208cfc5f54afe0bbc4d) и [руководство pyperf](https://pyperf.readthedocs.io/en/latest/system.html) | Сравнить обе траектории на общих метках с эталоном. Восстановить значения времени по парам, проверить порядок прогонов, уровень повторности и пределы обобщения на другие записи или платы. |
| Научное изложение | [K-Dense Peer Review, v2.4](https://github.com/K-Dense-AI/scientific-agent-skills/blob/c21d13b3cc2894680229ba9959a53281acb9200e/skills/peer-review/SKILL.md), [оригинальная статья √VINS](https://doi.org/10.1109/TRO.2025.3626607) и [публикация о EuRoC](https://doi.org/10.1177/0278364915620033) | Найти подтверждение каждому центральному утверждению, проверить принадлежность метода, ссылки, формулировку вклада и читаемость PDF. |

### Идентификация материалов

| Материал | SHA-256 |
|---|---|
| [ИТ-Стандарт, PDF](../it-standard-sqrtvins.pdf) | `1f6a2ca0a524889a603fde0492a714ce4c9bb04707532010cb71a06f2bbc522c` |
| `mnn-sqrtvins.pdf` из [архива рецензированного варианта МНН](mnn-as-reviewed.zip) | `b6d1683a6d9c3c63629790cb46310632258038f6641f4183b5b5f6bce0229ff5` |
| [Матрицы и траектории EuRoC](../../../../../tests/results/2026-11-23-euroc/evidence.zip) | `55779d96a7d2fa1bcee1f3af4d764cc4a8125683ed85946bce414c370f5d9faf` |
| [Архив профилирования](../../../../../tests/results/2026-11-23-euroc/timing/profiling.zip) | `c9a4fe2265bfca0f318806080fb4b4a02fa710d511dfbf06d676ccf35f613f54` |

### Внешняя реализация выравнивания

Скрипт [check_rpg_ate.py](check_rpg_ate.py) использует исходную функцию `align_umeyama` группы Robotics and Perception Group Цюрихского университета. Для каждой траектории фиксируется масштаб, подбираются угол рыскания и трёхмерный перенос. Входом служат сохранённые позы фильтра и эталонные координаты, SHA-256 которых проверяется отдельно для каждой записи. Допускается интерполяция внутри интервала до 20 мс. Испытание на этой стадии повторно оценивает записанные выходы фильтра.

| Запись | Общие метки | ATE FP32, м | ATE QR/FP64, м | Модуль разности ATE, мм |
|---|---:|---:|---:|---:|
| V1_01_easy | 2786 | 0,0505782406 | 0,0506169921 | 0,03875154 |
| V1_02_medium | 1583 | 0,0552201039 | 0,0552219041 | 0,00180017 |
| V1_03_difficult | 1994 | 0,0481483056 | 0,0481456701 | 0,00263545 |

Для повтора нужны Python 3.12 и NumPy 2.3.5 (использованные версии), архив эксперимента, три эталонных файла EuRoC в ZIP с путями `V1_*/mav0/state_groundtruth_estimate0/data.csv` и каталог `src/rpg_trajectory_evaluation` закреплённой версии UZH. На этой машине NumPy 2.5.1 уже не предоставляет внутреннее имя `np.linalg.linalg`, которое использует исходная версия UZH. [Код UZH](https://github.com/uzh-rpg/rpg_trajectory_evaluation/blob/8c8ceec55c5c5094a6494208cfc5f54afe0bbc4d/src/rpg_trajectory_evaluation/align_trajectory.py) · [данные EuRoC](https://projects.asl.ethz.ch/datasets/euroc-mav/)

```text
python check_rpg_ate.py evidence.zip reference.zip <путь_к_src/rpg_trajectory_evaluation>
```
