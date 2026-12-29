# Receipt Reader

Turns a photo of a receipt into a spreadsheet row, and checks that the sums add up.

Runs on your own computer with a free local model. No API key, no paid service.

## Set up

Install [Ollama](https://ollama.com) and Python 3.11 or newer, then:

```
ollama create local-ai -f Modelfile
pip install -r requirements.txt
```

If your computer is slow, set the environment variable `OLLAMA_TIMEOUT` to the number of seconds to wait
for a reply. Without it, that is 300.

## Use it

```
python receipts.py lunch.jpg taxi.jpg
python receipts.py march-receipts          # every photo in a folder
python receipts.py march-receipts --new    # only the photos that were not read before
python receipts.py example/receipt.png
python receipts.py --total
python receipts.py --total year
python receipts.py --total shop
python receipts.py --total shop 2026-03
python receipts.py --biggest 5      # the highest amounts
python receipts.py --check          # rows to compare with the paper
```

The example receipt is invented. A correct reading gives Sample Corner Shop, 1575 PKR, 2026-03-14.

## How it works

1. The photo is turned upright and shrunk, then read by a local vision model.
2. Code adds up the items, tax, tip and discount and compares them with the printed total.
3. Each receipt becomes a row in `expenses.csv`, marked `ok` or with what looks wrong.
4. A receipt with the same shop, date and total as an earlier one is marked as a possible repeat.

## Limits

- Check every row that is not `ok`. A row that is `ok` can still have a misspelled name.
- `--total` counts every row, including the ones marked for checking.
- Faded, crumpled or handwritten receipts are often misread.
- The automated tests (`pytest`) use a stand-in for the model. Answer quality with a real model
  has not been measured.
