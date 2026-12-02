import unittest
from nfe import key_fields, valid_key, money_cents, suggestions

def sample_key():
    prefix='35'+'2612'+'12345678000195'+'55'+'003'+'000000123'+'1'+'12345678'
    total, weight=0,2
    for char in reversed(prefix):
        total+=int(char)*weight
        weight=2 if weight==9 else weight+1
    mod=total%11
    return prefix+str(0 if mod<2 else 11-mod)

class Tests(unittest.TestCase):
    def test_key(self):
        key=sample_key()
        self.assertTrue(valid_key(key))
        self.assertEqual(key_fields(key)['number'],'123')
        self.assertEqual(key_fields(key)['series'],'3')
        self.assertEqual(key_fields(key)['issuer_cnpj'],'12.345.678/0001-95')
        self.assertFalse(valid_key(key[:-1]+str((int(key[-1])+1)%10)))
    def test_money(self):
        self.assertEqual(money_cents('R$ 1.250,50'),125050)
        self.assertEqual(money_cents('250,00'),25000)
        self.assertEqual(money_cents('1.250'),125000)
        with self.assertRaises(ValueError): money_cents('-10')
        with self.assertRaises(ValueError): money_cents('abc')
    def test_ocr(self):
        result=suggestions('DESTINATÁRIO / REMETENTE\nNOME / RAZÃO SOCIAL\nCLIENTE EXEMPLO LTDA\nVALOR TOTAL DA NOTA\n1.250,50')
        self.assertEqual(result['customer'],'CLIENTE EXEMPLO LTDA')
        self.assertEqual(result['total'],'1.250,50')
if __name__=='__main__': unittest.main()
