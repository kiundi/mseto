"""Build data/ingredients.csv from real sources. Owner: data workstream (tasks D1-D4).

Pipeline (each step a function, so you can test them one by one):
  1. read_kfct()        -> KFCT 2018 Excel (data/raw/KFCT_2018.xlsx, download it yourself)
  2. fill_amino_acids() -> USDA FoodData Central API for foods KFCT lacks AA data for
                           (free key: https://fdc.nal.usda.gov/api-key-signup; set FDC_API_KEY)
  3. add_phytate()      -> FAO/INFOODS PhyFoodComp where KFCT has no phytate value
  4. add_prices()       -> data/raw/prices.csv (market survey / IFPRI / WFP-HDX); record the date
  5. add_process_variants() -> fermented / precooked / roasted rows with adjusted values + cost
  6. write data/ingredients.csv and check it: pytest tests/test_data_contract.py

Keep raw downloads in data/raw/ (git-ignored). Commit only the final CSV plus this script.
"""


def main():
    raise NotImplementedError("Tasks D1-D4: see TASKS.md")


if __name__ == "__main__":
    main()
