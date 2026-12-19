"""Focused regressions for renewal, account category, costs and refreshed balances."""
import unittest
from unittest.mock import patch

from digicell import dialogue
from digicell.knowledge import normalize_order
from digicell.payments import remember_funding_limits, funding_allowed
from tests.test_payments import account, turn, pack


class SubmissionRegressions(unittest.TestCase):
    def setUp(self):
        self.a = account(mobile_q=1000, wallet_q=500)
        self.state = {}
        self.seq = 0
        self.charge = patch.object(dialogue, 'confirm').start()
        self.addCleanup(patch.stopall)
        patch.object(dialogue.KB.ai, 'enabled', False).start()

    def ask(self, message):
        self.seq += 1
        result = dialogue.respond(dict(turn(str(self.seq)), message=message), self.a, self.state)
        remember_funding_limits(normalize_order(message), self.a, self.state)
        return result

    def test_all_pack_renewal_keeps_remaining_data(self):
        self.a['packs'] = [pack(40, 'NET-01'), pack(10, 'NET-09')]
        reply = self.ask('Bütün internet paketlərinin avtomatik yenilənməsini dayandırmaq istəyirəm.')
        self.assertIn('*100*00#', reply['reply'])
        self.assertNotIn('*100*0#', reply['reply'])
        self.assertNotIn('STOP', reply['reply'])
        self.assertEqual(set(reply['source_ids']), {'NET-07','NET-10','NET-14','HP-01'})
        self.charge.assert_not_called()

    def test_named_pack_renewal_does_not_offer_full_cancellation(self):
        for size, code in ((2, 'NET-10'), (3, 'NET-07')):
            reply = self.ask(f'{size} GB paketin avtomatik yenilənməsini dayandır.')
            self.assertIn(code, reply['source_ids'])
            self.assertNotIn('STOP', reply['reply'].upper())
            self.assertNotIn('*100*0#', reply['reply'])

    def test_preserving_data_warns_about_loss_without_cancel_commands(self):
        self.a['packs'] = [pack(42, 'NET-09')]
        reply = self.ask('Paket yenilənməsin, amma qalan internetimi itirmək istəmirəm.')
        self.assertTrue({'NET-10', 'NET-11'} <= set(reply['source_ids']))
        self.assertIn('qalıq trafiki silər', reply['reply'])
        self.assertIn('bunu etməyin', reply['reply'])
        self.assertNotIn('STOP', reply['reply'].upper())
        self.assertNotIn('*100*0#', reply['reply'])
        self.charge.assert_not_called()

    def test_full_cancellation_still_has_its_own_instructions(self):
        reply = self.ask('Bütün internet paketlərini dərhal ləğv et.')
        self.assertIn('NET-29', reply['source_ids'])
        self.assertIn('*100*0#', reply['reply'])

    def test_negated_renewal_allows_explicit_full_cancellation(self):
        for question, code in (
            ('2 GB paketin yenilənməsini deyil, özünü ləğv et', 'NET-11'),
            ('3 GB paketin yenilənməsini deyil, özünü ləğv et', 'NET-29'),
            ('3 GB paketin avtomatik yenilənməsi lazım deyil, paketi dərhal ləğv et', 'NET-29'),
            ('Bütün internet paketlərinin yenilənməsini deyil, özünü ləğv et', 'NET-29'),
            ('Günlük paketin yenilənməsini deyil, özünü ləğv et', 'NET-15'),
        ):
            with self.subTest(question=question):
                reply = self.ask(question)
                self.assertIn(code, reply['source_ids'])
                self.assertNotIn('pending', self.state)
        self.charge.assert_not_called()

    def test_denied_corporate_profile_clears_previous_claim(self):
        self.ask('Nömrəm korporativdir.')
        self.assertTrue(self.state['corporate'])
        self.ask('Mənim korporativ nömrəm yoxdur.')
        self.assertFalse(self.state.get('corporate'))
        self.assertEqual(self.ask('2 GB al')['kind'], 'quote')

    def test_daily_renewal_does_not_suggest_deleting_pack(self):
        reply = self.ask('1,5 GB günlük paketin avtomatik yenilənməsini ləğv et.')
        self.assertIn('NET-14', reply['source_ids'])
        self.assertNotIn('NET-15', reply['source_ids'])
        self.assertNotIn('STOP', reply['reply'])

    def test_general_corporate_faq_does_not_change_personal_account(self):
        for question in ('Korporativ nömrələrdə həftəlik paket olur?',
                         'Şirkət nömrəsində 2 GB paket almaq olarmı?',
                         'Əgər nömrəm korporativdirsə, 2 GB ala bilərəm?',
                         'Mənim korporativ nömrəm yoxdur.',
                         'Nömrəm korporativdir?'):
            with self.subTest(question=question):
                self.state = {}
                self.ask(question)
                self.assertFalse(self.state.get('corporate'))
                self.assertEqual(self.ask('2 GB həftəlik paket al')['kind'], 'quote')
        self.charge.assert_not_called()

    def test_explicit_corporate_profile_still_blocks_weekly(self):
        self.ask('Korporativ nömrədir.')
        self.assertTrue(self.state['corporate'])
        self.ask('2 GB al')
        self.assertNotIn('pending', self.state)
        self.ask('Korporativ deyil, şəxsi nömrədir.')
        self.assertEqual(self.ask('2 GB al')['kind'], 'quote')

    def test_payment_negation_does_not_erase_corporate_profile(self):
        for message in (
            'Nömrəm korporativdir, pulqabından yox, mobil balansdan 2 GB al.',
            'Nömrəm korporativdir, 2 GB yox, 3 GB al.',
        ):
            with self.subTest(message=message):
                self.state = {}
                self.ask(message)
                self.assertTrue(self.state.get('corporate'))
                self.ask('2 GB al')
                self.assertNotIn('pending', self.state)
        self.charge.assert_not_called()

    def test_both_purchase_counts_are_bound_to_their_packages(self):
        for question in ('4 dəfə 3 GB ilə 2 dəfə 6 GB arasında qiymət fərqi nədir?',
                         'İki dəfə 6 GB ilə dörd dəfə 3 GB arasında qiymət fərqi nədir?',
                         '3 GB paketini 4 dəfə və 2 dəfə 6 GB almağın qiymət fərqi nədir?',
                         '4 dəfə 3 GB və 6 GB paketini 2 dəfə almağın qiymət fərqi nədir?',
                         '3 GB paketini 4 dəfə və 6 GB paketini 2 dəfə almağın qiymət fərqi nədir?',
                         '4 dəfə 3 GB 2 dəfə 6 GB qiymət fərqi nədir?'):
            with self.subTest(question=question):
                reply = self.ask(question)['reply']
                self.assertIn('36,00 AZN', reply)
                self.assertIn('24,00 AZN', reply)
                self.assertIn('Fərq 12,00 AZN', reply)
                self.assertNotIn('pending', self.state)
        self.charge.assert_not_called()

    def test_mobile_cap_survives_balance_drop_without_stale_reserve(self):
        self.ask('Mobil balansımdan ən çox 4 manat xərclə.')
        self.assertEqual(self.state['mobile_cap'], 400)
        self.a['mobile_q'] = 400
        reply = self.ask('2 GB al')
        self.assertEqual(reply['kind'], 'quote')
        self.assertEqual(self.state['reserve_mobile'], 0)
        self.assertTrue(funding_allowed(self.state['pending'], self.state))
        self.charge.assert_not_called()

    def test_mobile_cap_is_not_relaxed_after_top_up(self):
        self.a['mobile_q'] = 400
        self.ask('Mobil balansımdan ən çox 4 manat xərclə.')
        self.a['mobile_q'] = 1000
        self.ask('3 GB al')
        self.assertNotIn('pending', self.state)
        self.assertEqual(self.state['mobile_cap'], 400)

    def test_wallet_reserve_is_rebased_after_top_up(self):
        self.a['mobile_q'] = 600
        self.ask('Pulqabımda 3 manat qalsın.')
        self.assertEqual(self.state['wallet_floor'], 300)
        self.a['wallet_q'] = 600
        reply = self.ask('3 GB al')
        self.assertEqual(reply['kind'], 'quote')
        self.assertEqual(self.state['wallet_limit'], 300)
        self.assertTrue(funding_allowed(self.state['pending'], self.state))

    def test_explicit_wallet_cap_stays_fixed_after_top_up(self):
        self.a['mobile_q'] = 600
        self.ask('Pulqabımdan ən çox 2 manat istifadə et.')
        self.a['wallet_q'] = 1000
        self.ask('3 GB al')
        self.assertNotIn('pending', self.state)
        self.assertEqual(self.state['wallet_limit'], 200)
