# 데이터셋 구조 점검 리포트

- 생성 시각: 2026-10-07 17:51
- pandas 3.0.6, numpy 2.5.3
- 모드: 전체 스캔

## data 폴더 전체 파일 목록

| 파일 | 크기 | 점검 여부 |
|---|---|---|
| `favorita-grocery-sales-forecasting\holidays_events.csv\holidays_events.csv` | 21.8 KB | O |
| `favorita-grocery-sales-forecasting\holidays_events.csv.7z` | 1.9 KB | - |
| `favorita-grocery-sales-forecasting\items.csv\items.csv` | 99.5 KB | O |
| `favorita-grocery-sales-forecasting\items.csv.7z` | 14.0 KB | - |
| `favorita-grocery-sales-forecasting\sample_submission.csv\sample_submission.csv` | 38.6 MB | O |
| `favorita-grocery-sales-forecasting\sample_submission.csv.7z` | 650.9 KB | - |
| `favorita-grocery-sales-forecasting\stores.csv\stores.csv` | 1.4 KB | O |
| `favorita-grocery-sales-forecasting\stores.csv.7z` | 648.0 B | - |
| `favorita-grocery-sales-forecasting\test.csv\test.csv` | 120.3 MB | O |
| `favorita-grocery-sales-forecasting\test.csv.7z` | 4.7 MB | - |
| `favorita-grocery-sales-forecasting\train.csv\train.csv` | 4.7 GB | O |
| `favorita-grocery-sales-forecasting\train.csv.7z` | 452.1 MB | - |
| `favorita-grocery-sales-forecasting\transactions.csv\transactions.csv` | 1.5 MB | O |
| `favorita-grocery-sales-forecasting\transactions.csv.7z` | 214.4 KB | - |
| `sales_train_evaluation.csv\sales_train_evaluation.csv` | 116.1 MB | O |
| `train.parquet` | 1.7 GB | O |
| `train_lite.csv` | 741.1 MB | O |
| `trans-prod.xlsx` | 34.0 MB | O |

## 여러 파일에 공통으로 등장하는 컬럼 (조인 키 후보, 대소문자 무시)

- `date`: holidays_events.csv, test.csv, train.csv, train_lite.csv, transactions.csv
- `id`: sales_train_evaluation.csv, sample_submission.csv, test.csv, train.csv
- `item_nbr`: items.csv, test.csv, train.csv, train_lite.csv
- `onpromotion`: test.csv, train.csv, train_lite.csv
- `store_id`: sales_train_evaluation.csv, trans-prod.xlsx [시트: transaction_data(RightJoin)]
- `store_nbr`: stores.csv, test.csv, train.csv, train_lite.csv, transactions.csv
- `type`: holidays_events.csv, stores.csv
- `unit_sales`: sample_submission.csv, train.csv, train_lite.csv

## holidays_events.csv

- 경로: `data\favorita-grocery-sales-forecasting\holidays_events.csv\holidays_events.csv`
- 파일 크기: 21.8 KB
- 전체 행 수: 350
- 통계에 사용한 행 수: 350 (전체)
- 컬럼 수: 6
- 첫 청크(350행) 내 완전 중복 행: 0
- 처리 시간: 0.1초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| date | str | 날짜 | 0.00 | 312 | 2012-03-02 | 2017-12-26 | - | - |  |
| type | str | 범주/문자 | 0.00 | 6 |  |  | - | - | Holiday(221), Event(56), Additional(51), Transfer(12), Bridge(5), Work Day(5) |
| locale | str | 범주/문자 | 0.00 | 3 |  |  | - | - | National(174), Local(152), Regional(24) |
| locale_name | str | 범주/문자 | 0.00 | 24 |  |  | - | - | Ecuador(174), Quito(13), Riobamba(12), Guaranda(12), Latacunga(12), Ambato(12), Guayaquil(11), Cuenca(7) |
| description | str | 범주/문자 | 0.00 | 103 |  |  | - | - | Carnaval(10), Fundacion de Cuenca(7), Fundacion de Ibarra(7), Fundacion de Manta(6), Provincializacion de Coto(6), Cantonizacion de Libertad(6), Cantonizacion de Riobamba(6), Cantonizacion del Puyo(6) |
| transferred | bool | 범주 | 0.00 | 2 |  |  | - | - | False(338), True(12) |

앞 5행:

```
         date     type    locale locale_name                    description  transferred
0  2012-03-02  Holiday     Local       Manta             Fundacion de Manta        False
1  2012-04-01  Holiday  Regional    Cotopaxi  Provincializacion de Cotopaxi        False
2  2012-04-12  Holiday     Local      Cuenca            Fundacion de Cuenca        False
3  2012-04-14  Holiday     Local    Libertad      Cantonizacion de Libertad        False
4  2012-04-21  Holiday     Local    Riobamba      Cantonizacion de Riobamba        False
```

## items.csv

- 경로: `data\favorita-grocery-sales-forecasting\items.csv\items.csv`
- 파일 크기: 99.5 KB
- 전체 행 수: 4,100
- 통계에 사용한 행 수: 4,100 (전체)
- 컬럼 수: 4
- 첫 청크(4,100행) 내 완전 중복 행: 0
- 처리 시간: 0.0초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| item_nbr | int64 | 정수 | 0.00 | 4,100 | 96995 | 2134244 | 0.0 | 0 |  |
| family | str | 범주/문자 | 0.00 | 33 |  |  | - | - | GROCERY I(1,334), BEVERAGES(613), CLEANING(446), PRODUCE(306), DAIRY(242), PERSONAL CARE(153), BREAD/BAKERY(134), HOME CARE(108) |
| class | int64 | 정수 | 0.00 | 337 | 1002 | 7780 | 0.0 | 0 |  |
| perishable | int64 | 정수 | 0.00 | 2 | 0 | 1 | 76.0 | 0 |  |

앞 5행:

```
   item_nbr        family  class  perishable
0     96995     GROCERY I   1093           0
1     99197     GROCERY I   1067           0
2    103501      CLEANING   3008           0
3    103520     GROCERY I   1028           0
4    103665  BREAD/BAKERY   2712           1
```

## sample_submission.csv

- 경로: `data\favorita-grocery-sales-forecasting\sample_submission.csv\sample_submission.csv`
- 파일 크기: 38.6 MB
- 전체 행 수: 3,370,464
- 통계에 사용한 행 수: 3,370,464 (전체)
- 컬럼 수: 2
- 첫 청크(1,000,000행) 내 완전 중복 행: 0
- 처리 시간: 1.7초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| id | int64 | 정수 | 0.00 | >200,000 | 125497040 | 128867503 | 0.0 | 0 |  |
| unit_sales | int64 | 정수 | 0.00 | 1 | 0 | 0 | 100.0 | 0 |  |

앞 5행:

```
          id  unit_sales
0  125497040           0
1  125497041           0
2  125497042           0
3  125497043           0
4  125497044           0
```

## stores.csv

- 경로: `data\favorita-grocery-sales-forecasting\stores.csv\stores.csv`
- 파일 크기: 1.4 KB
- 전체 행 수: 54
- 통계에 사용한 행 수: 54 (전체)
- 컬럼 수: 5
- 첫 청크(54행) 내 완전 중복 행: 0
- 처리 시간: 0.0초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| store_nbr | int64 | 정수 | 0.00 | 54 | 1 | 54 | 0.0 | 0 |  |
| city | str | 범주/문자 | 0.00 | 22 |  |  | - | - | Quito(18), Guayaquil(8), Santo Domingo(3), Cuenca(3), Latacunga(2), Ambato(2), Machala(2), Manta(2) |
| state | str | 범주/문자 | 0.00 | 16 |  |  | - | - | Pichincha(19), Guayas(11), Santo Domingo de los Tsac(3), Azuay(3), Manabi(3), Cotopaxi(2), Tungurahua(2), Los Rios(2) |
| type | str | 범주/문자 | 0.00 | 5 |  |  | - | - | D(18), C(15), A(9), B(8), E(4) |
| cluster | int64 | 정수 | 0.00 | 17 | 1 | 17 | 0.0 | 0 |  |

앞 5행:

```
   store_nbr           city                          state type  cluster
0          1          Quito                      Pichincha    D       13
1          2          Quito                      Pichincha    D       13
2          3          Quito                      Pichincha    D        8
3          4          Quito                      Pichincha    D        9
4          5  Santo Domingo  Santo Domingo de los Tsach...    D        4
```

## test.csv

- 경로: `data\favorita-grocery-sales-forecasting\test.csv\test.csv`
- 파일 크기: 120.3 MB
- 전체 행 수: 3,370,464
- 통계에 사용한 행 수: 3,370,464 (전체)
- 컬럼 수: 5
- 첫 청크(1,000,000행) 내 완전 중복 행: 0
- 처리 시간: 4.9초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| id | int64 | 정수 | 0.00 | >200,000 | 125497040 | 128867503 | 0.0 | 0 |  |
| date | str | 날짜 | 0.00 | 16 | 2017-08-16 | 2017-08-31 | - | - |  |
| store_nbr | int64 | 정수 | 0.00 | 54 | 1 | 54 | 0.0 | 0 |  |
| item_nbr | int64 | 정수 | 0.00 | 3,901 | 96995 | 2134244 | 0.0 | 0 |  |
| onpromotion | bool | 범주 | 0.00 | 2 |  |  | - | - | False(3,171,867), True(198,597) |

앞 5행:

```
          id        date  store_nbr  item_nbr  onpromotion
0  125497040  2017-08-16          1     96995        False
1  125497041  2017-08-16          1     99197        False
2  125497042  2017-08-16          1    103501        False
3  125497043  2017-08-16          1    103520        False
4  125497044  2017-08-16          1    103665        False
```

## train.csv

- 경로: `data\favorita-grocery-sales-forecasting\train.csv\train.csv`
- 파일 크기: 4.7 GB
- 전체 행 수: 125,497,040
- 통계에 사용한 행 수: 125,497,040 (전체)
- 컬럼 수: 6
- 첫 청크(1,000,000행) 내 완전 중복 행: 0
- 처리 시간: 232.6초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| id | int64 | 정수 | 0.00 | >200,000 | 0 | 125497039 | 0.0 | 0 |  |
| date | str | 날짜 | 0.00 | 1,684 | 2013-01-01 | 2017-08-15 | - | - |  |
| store_nbr | int64 | 정수 | 0.00 | 54 | 1 | 54 | 0.0 | 0 |  |
| item_nbr | int64 | 정수 | 0.00 | 4,036 | 96995 | 2127114 | 0.0 | 0 |  |
| unit_sales | float64 | 실수 | 0.00 | - | -1.537e+04 | 8.944e+04 | 0.0 | 7,795 |  |
| onpromotion | float64 | 실수 | 17.26 | - | 0 | 1 | 76.5 | 0 |  |

앞 5행:

```
   id        date  store_nbr  item_nbr  unit_sales  onpromotion
0   0  2013-01-01         25    103665         7.0          NaN
1   1  2013-01-01         25    105574         1.0          NaN
2   2  2013-01-01         25    105575         2.0          NaN
3   3  2013-01-01         25    108079         1.0          NaN
4   4  2013-01-01         25    108701         1.0          NaN
```

## transactions.csv

- 경로: `data\favorita-grocery-sales-forecasting\transactions.csv\transactions.csv`
- 파일 크기: 1.5 MB
- 전체 행 수: 83,488
- 통계에 사용한 행 수: 83,488 (전체)
- 컬럼 수: 3
- 첫 청크(83,488행) 내 완전 중복 행: 0
- 처리 시간: 0.4초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| date | str | 날짜 | 0.00 | 1,682 | 2013-01-01 | 2017-08-15 | - | - |  |
| store_nbr | int64 | 정수 | 0.00 | 54 | 1 | 54 | 0.0 | 0 |  |
| transactions | int64 | 정수 | 0.00 | 4,993 | 5 | 8359 | 0.0 | 0 |  |

앞 5행:

```
         date  store_nbr  transactions
0  2013-01-01         25           770
1  2013-01-02          1          2111
2  2013-01-02          2          2358
3  2013-01-02          3          3487
4  2013-01-02          4          1922
```

## sales_train_evaluation.csv

- 경로: `data\sales_train_evaluation.csv\sales_train_evaluation.csv`
- 파일 크기: 116.1 MB
- 전체 행 수: 30,490
- 통계에 사용한 행 수: 30,490 (전체)
- 컬럼 수: 1,947 (그중 wide 날짜형 컬럼 1,941개)
- 첫 청크(30,490행) 내 완전 중복 행: 0
- 처리 시간: 42.5초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| id | str | 범주/문자 | 0.00 | 30,490 |  |  | - | - | (종류 많음) |
| item_id | str | 범주/문자 | 0.00 | 3,049 |  |  | - | - | (종류 많음) |
| dept_id | str | 범주/문자 | 0.00 | 7 |  |  | - | - | FOODS_3(8,230), HOUSEHOLD_1(5,320), HOUSEHOLD_2(5,150), HOBBIES_1(4,160), FOODS_2(3,980), FOODS_1(2,160), HOBBIES_2(1,490) |
| cat_id | str | 범주/문자 | 0.00 | 3 |  |  | - | - | FOODS(14,370), HOUSEHOLD(10,470), HOBBIES(5,650) |
| store_id | str | 범주/문자 | 0.00 | 10 |  |  | - | - | CA_1(3,049), CA_2(3,049), CA_3(3,049), CA_4(3,049), TX_1(3,049), TX_2(3,049), TX_3(3,049), WI_1(3,049) |
| state_id | str | 범주/문자 | 0.00 | 3 |  |  | - | - | CA(12,196), TX(9,147), WI(9,147) |

**wide 날짜형 블록 요약**

- 범위: `d_1` ~ `d_1941` (1,941개 컬럼)
- 셀 결측%: 0.00 / 0 비율%: 68.0 / 음수 셀: 0
- 값 합계: 66,927,173 / 모든 날짜가 0인 행: 0

앞 5행:

```
                              id        item_id    dept_id   cat_id store_id state_id  d_1  ...  d_1935  d_1936  d_1937  d_1938  d_1939  d_1940  d_1941
0  HOBBIES_1_001_CA_1_evaluation  HOBBIES_1_001  HOBBIES_1  HOBBIES     CA_1       CA    0  ...       0       0       0       3       3       0       1
1  HOBBIES_1_002_CA_1_evaluation  HOBBIES_1_002  HOBBIES_1  HOBBIES     CA_1       CA    0  ...       1       1       0       0       0       0       0
2  HOBBIES_1_003_CA_1_evaluation  HOBBIES_1_003  HOBBIES_1  HOBBIES     CA_1       CA    0  ...       0       0       0       2       3       0       1
3  HOBBIES_1_004_CA_1_evaluation  HOBBIES_1_004  HOBBIES_1  HOBBIES     CA_1       CA    0  ...       4       0       1       3       0       2       6
4  HOBBIES_1_005_CA_1_evaluation  HOBBIES_1_005  HOBBIES_1  HOBBIES     CA_1       CA    0  ...       2       1       0       0       2       1       0
```

## train.parquet

읽기 실패: `TypeError: unhashable type: 'numpy.ndarray'`

## train_lite.csv

- 경로: `data\train_lite.csv`
- 파일 크기: 741.1 MB
- 전체 행 수: 23,808,261
- 통계에 사용한 행 수: 23,808,261 (전체)
- 컬럼 수: 5
- 첫 청크(1,000,000행) 내 완전 중복 행: 0
- 처리 시간: 57.5초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| date | str | 날짜 | 0.00 | 227 | 2017-01-01 | 2017-08-15 | - | - |  |
| store_nbr | int64 | 정수 | 0.00 | 54 | 1 | 54 | 0.0 | 0 |  |
| item_nbr | int64 | 정수 | 0.00 | 4,018 | 96995 | 2127114 | 0.0 | 0 |  |
| unit_sales | float64 | 실수 | 0.00 | - | -1e+04 | 1.715e+04 | 0.0 | 1,633 |  |
| onpromotion | bool | 범주 | 0.00 | 2 |  |  | - | - | False(21,058,612), True(2,749,649) |

앞 5행:

```
         date  store_nbr  item_nbr  unit_sales  onpromotion
0  2017-01-01         25     99197         1.0        False
1  2017-01-01         25    103665         7.0        False
2  2017-01-01         25    105574         1.0        False
3  2017-01-01         25    105857         4.0        False
4  2017-01-01         25    106716         2.0        False
```

## trans-prod.xlsx [시트: transaction_data(RightJoin)]

- 경로: `data\trans-prod.xlsx`
- 파일 크기: 34.0 MB
- 전체 행 수: 517,955
- 통계에 사용한 행 수: 517,955 (전체)
- 컬럼 수: 14
- 첫 청크(517,955행) 내 완전 중복 행: 838
- 처리 시간: 123.2초

| 컬럼 | dtype | 판정 | 결측% | 고유값 수 | 최솟값 | 최댓값 | 0 비율% | 음수 개수 | 상위값(빈도) |
|---|---|---|---|---|---|---|---|---|---|
| household_key | int64 | 정수 | 0.00 | 2,490 | 1 | 2500 | 0.0 | 0 |  |
| DAY | int64 | 정수 | 0.00 | 710 | 1 | 711 | 0.0 | 0 |  |
| PRODUCT_ID | int64 | 정수 | 0.00 | 6,773 | 26190 | 18203921 | 0.0 | 0 |  |
| QUANTITY | int64 | 정수 | 0.00 | 32 | 0 | 40 | 0.2 | 0 |  |
| SALES_VALUE | float64 | 실수 | 0.00 | - | 0 | 77.37 | 0.3 | 0 |  |
| STORE_ID | int64 | 정수 | 0.00 | 440 | 2 | 34280 | 0.0 | 0 |  |
| RETAIL_DISC | float64 | 실수 | 0.00 | - | -33.58 | 0.79 | 52.8 | 244,668 |  |
| WEEK_NO | int64 | 정수 | 0.00 | 102 | 1 | 102 | 0.0 | 0 |  |
| product.PRODUCT_ID | int64 | 정수 | 0.00 | 6,773 | 26190 | 18203921 | 0.0 | 0 |  |
| product.MANUFACTURER | int64 | 정수 | 0.00 | 576 | 2 | 6380 | 0.0 | 0 |  |
| product.DEPARTMENT | str | 범주/문자 | 0.00 | 6 |  |  | - | - | GROCERY(331,627), PRODUCE(171,486), DELI(13,914), TRAVEL & LEISUR(861), DAIRY DELI(53), NUTRITION(14) |
| product.BRAND | str | 범주/문자 | 0.00 | 2 |  |  | - | - | National(266,530), Private(251,425) |
| product.COMMODITY_DESC | str | 범주/문자 | 0.00 | 25 |  |  | - | - | FLUID MILK PRODUCTS(85,630), CHEESE(74,885), YOGURT(44,697), VEGETABLES - SHELF STABLE(41,612), TROPICAL FRUIT(34,442), EGGS(28,420), MILK BY-PRODUCTS(23,026), FRUIT - SHELF STABLE(21,536) |
| product.SUB_COMMODITY_DESC | str | 범주/문자 | 0.00 | 227 |  |  | - | - | FLUID MILK WHITE ONLY(65,764), YOGURT NOT MULTI-PACKS(37,440), BANANAS(30,436), SHREDDED CHEESE(27,343), EGGS - LARGE(13,290), IWS SINGLE CHEESE(11,935), POTATOES RUSSET (BULK&BAG(9,704), EGGS - X-LARGE(9,507) |

앞 5행:

```
   household_key  DAY  PRODUCT_ID  QUANTITY  SALES_VALUE  STORE_ID  RETAIL_DISC  WEEK_NO  product.PRODUCT_ID  product.MANUFACTURER product.DEPARTMENT product.BRAND product.COMMODITY_DESC  product.SUB_COMMODITY_DESC
0           2375    1     1004906         1         1.39       364         -0.6        1             1004906                    69            PRODUCE       Private               POTATOES  POTATOES RUSSET (BULK&BAG)
1           1929    4     1004906         1         1.39       441         -0.6        1             1004906                    69            PRODUCE       Private               POTATOES  POTATOES RUSSET (BULK&BAG)
2            568    4     1004906         1         1.39       446         -0.6        1             1004906                    69            PRODUCE       Private               POTATOES  POTATOES RUSSET (BULK&BAG)
3            887    5     1004906         1         1.39       298         -0.6        1             1004906                    69            PRODUCE       Private               POTATOES  POTATOES RUSSET (BULK&BAG)
4            175    7     1004906         1         1.99       446          0.0        2             1004906                    69            PRODUCE       Private               POTATOES  POTATOES RUSSET (BULK&BAG)
```
