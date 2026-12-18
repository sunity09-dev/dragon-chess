"""Run offline with python -B -m unittest. No live input."""
import random
import unittest
from unittest.mock import patch
from controller import Controller, confirms
from solver import candidates, matches, choose, gravity, reward, SPELLS
from vision import layout, read_board, usable
import windows as win

A=tuple(map(int,'12345121' '35326563' '35236155' '26434554'
                '32362416' '61415462' '15354664' '22643211'))
B=tuple(map(int,'22523162' '36234353' '53436451' '56144163'
                '35424252' '35343662' '54365211' '66114121'))
TARGET=(17,layout(0,0,2560,1440))


class TestSolver(unittest.TestCase):
    def test_examples(self):
        self.assertEqual(len(list(candidates(A,8))),12)
        m=choose(A,8)
        self.assertEqual((m.a,m.b,m.waves),(34,35,2))
        m=choose(B,8)
        self.assertEqual((m.a,m.b,m.longest),(2,10,4))
        self.assertEqual(m.creates,(10,))
        self.assertIn((20,21,(12,)),[(x.a,x.b,x.creates) for x in candidates(B,8)])

    def test_rewards(self):
        for hero in range(1,7):
            self.assertEqual(reward(hero,3),0)
            self.assertEqual(reward(hero,5),reward(hero,6))
            self.assertGreater(SPELLS[reward(hero,6)][1],SPELLS[reward(hero,4)][1])

    def test_setup_four(self):
        board=tuple(map(int,'1312263623652251645433561452324332151646452316146112446556533425'))
        self.assertTrue(all(m.longest==3 for m in candidates(board,8)))
        m=choose(board,8)
        self.assertEqual((m.a,m.b,m.follow),(46,47,(21,29,4)))
        after=list(board)
        after[46],after[47]=after[47],after[46]
        gravity(after,set().union(*matches(after,8)),8)
        after[21],after[29]=after[29],after[21]
        self.assertIn((28,29,30,31),matches(after,8))

    def test_setup_five(self):
        board=tuple(map(int,'6344345245113643233612523465542524255166451332351163566445213223'))
        m=choose(board,8)
        self.assertEqual((m.a,m.b,m.follow),(44,52,(43,44,5)))
        self.assertNotEqual(choose(board,8,{(44,52)})[:2],m[:2])

    def test_six(self):
        rows=['354655','422413','243323','262145','411221','331233']
        board=list(map(int,''.join(rows)))
        m=next(m for m in candidates(board,6) if (m.a,m.b)==(20,21))
        self.assertEqual(m.longest,6)
        self.assertEqual(m.creates,(19,))

    def test_powerful(self):
        a=list(A)
        a[10]|=16
        self.assertIn(19,choose(a,8).casts)

    def test_special(self):
        a=list(A)
        a[10]|=8
        self.assertEqual(choose(a,8).activated,1)

    def test_five(self):
        a=list(map(int,'12123' '23531' '33433' '45125' '12345'))
        a[7]=3
        a[6]=2
        self.assertEqual(choose(a,5).longest,5)

    def test_unknown(self):
        self.assertFalse(matches([0]*64,8))
        self.assertIsNone(choose([0]*64,8))
        self.assertFalse(usable(read_board(bytes(480*480*4),480)))

    def test_fall(self):
        a=[1,2,3,4,5,6,1,1,1]
        gravity(a,{6,7,8},3)
        self.assertEqual(a,[0,0,0,1,2,3,4,5,6])

    def test_random_legal_swaps(self):
        rng=random.Random(137)
        for _ in range(80):
            b=[]
            for i in range(64):
                choices=set(range(1,7))
                if i%8>=2 and b[-1]==b[-2]:
                    choices.discard(b[-1])
                if i>=16 and b[-8]==b[-16]:
                    choices.discard(b[-8])
                b.append(rng.choice(sorted(choices)))
            for m in candidates(b,8):
                self.assertEqual(abs(m.a//8-m.b//8)+abs(m.a%8-m.b%8),1)
                tmp=b.copy()
                tmp[m.a],tmp[m.b]=tmp[m.b],tmp[m.a]
                self.assertTrue(any(m.a in r or m.b in r for r in matches(tmp,8)))


class TestControls(unittest.TestCase):
    def setUp(self):
        self.c=Controller()

    def arm(self):
        self.assertIsNone(self.c.observe(TARGET,A,0,toggle=True))
        self.assertIsNone(self.c.observe(TARGET,A,.1))
        self.assertEqual(self.c.observe(TARGET,A,.5),choose(A,8))

    def test_read_only(self):
        for i in range(8):
            self.assertIsNone(self.c.observe(TARGET,A,i*.1))
        self.assertEqual(self.c.move,choose(A,8))
        self.assertFalse(self.c.auto)

    def test_stop(self):
        self.arm()
        self.assertIsNone(self.c.observe(TARGET,A,.6,halt=True))
        self.assertFalse(self.c.auto)

    def test_focus(self):
        self.arm()
        self.c.observe(None,(),.6)
        self.assertFalse(self.c.auto)
        self.assertIsNone(self.c.observe(TARGET,B,.9))

    def test_between_rounds(self):
        self.arm()
        self.c.submitted(.6)
        for t in (1,9,19,45,95,120):
            self.assertIsNone(self.c.observe(TARGET,(0,)*64,t))
            self.assertTrue(self.c.auto)
            self.assertIsNone(self.c.move)
        for t in (121,121.1,121.3):
            self.assertIsNone(self.c.observe(TARGET,A,t))
        self.assertEqual(self.c.observe(TARGET,A,121.5),choose(A,8))
        self.assertEqual(self.c.sent,1)
        self.assertTrue(self.c.auto)

    def test_long_grey_board_and_focus(self):
        self.arm()
        for t in (1,25,120):
            self.assertIsNone(self.c.observe(TARGET,(1,)*14+(0,)*50,t))
            self.assertTrue(self.c.auto)
        self.c.observe(None,(),125)
        for t in (126,127,128):
            self.assertIsNone(self.c.observe(TARGET,A,t))
        self.assertFalse(self.c.auto)

    def test_single_does_not_restart(self):
        self.c.single=True
        self.arm()
        self.c.submitted(.6)
        for t in (1,19):
            self.assertIsNone(self.c.observe(TARGET,(0,)*64,t))
        self.assertFalse(self.c.auto)

    def test_long_cascade(self):
        self.arm()
        self.c.submitted(.6)
        for i in range(50):
            board=((0,)*64, A[:40]+(0,)*24, (1,1,1)+B[3:])[i%3]
            self.assertIsNone(self.c.observe(TARGET,board,.7+i*.15))
            self.assertTrue(self.c.auto)
        for t in (8.2,8.27):
            self.assertIsNone(self.c.observe(TARGET,B,t))
        self.assertEqual(self.c.observe(TARGET,B,8.34),choose(B,8))

    def test_flashing_and_partial(self):
        self.arm()
        self.c.submitted(.6)
        for i in range(7):
            b=list(B)
            for j in range(50,60+i%2):
                b[j]=0
            move=self.c.observe(TARGET,b,.7+i*.06)
            if i<5:
                self.assertIsNone(move)
        self.assertTrue(move)
        self.assertTrue(confirms(b,B,move))
        b[move.a]=0
        self.assertFalse(confirms(B,b,move))

    def test_stop_during_cascade(self):
        self.arm()
        self.c.submitted(.6)
        self.c.observe(TARGET,(0,)*64,1,halt=True)
        for t in (1.2,1.4,1.6):
            self.assertIsNone(self.c.observe(TARGET,B,t))
        self.assertFalse(self.c.auto)

    def test_one_step(self):
        self.c.single=True
        self.arm()
        self.c.submitted(.6)
        for t in (1,1.2,1.4,1.6):
            self.assertIsNone(self.c.observe(TARGET,B,t))
        self.assertFalse(self.c.auto)

    def test_no_repeat(self):
        self.arm()
        pairs=set()
        for start in (.6,2.7,4.8):
            m=self.c.move
            self.assertNotIn((m.a,m.b),pairs)
            pairs.add((m.a,m.b))
            self.c.submitted(start)
            for dt in (.1,.2,.4,1.4):
                self.assertIsNone(self.c.observe(TARGET,A,start+dt))
            self.c.observe(TARGET,A,start+2)
        self.assertFalse(self.c.auto)

    def test_new_board(self):
        self.arm()
        self.c.submitted(.6)
        for t in (.7,.8):
            self.assertIsNone(self.c.observe(TARGET,B,t))
        self.assertEqual(self.c.observe(TARGET,B,1),choose(B,8))

    def test_release_on_interrupt(self):
        events=[]
        fake=[(0,0)]
        def move(x,y):
            fake[0]=(x,y)
        with patch.multiple(win,mouse=lambda flag,*a:events.append(flag),
                            move_to=move,cursor=lambda:fake[0],game=lambda:TARGET,
                            down=lambda k:False,window_at=lambda pt:17,
                            stop_key=lambda:bool(events)):
            self.assertFalse(win.drag(TARGET,choose(A,8)))
        self.assertEqual(events,[2,4])


if __name__=='__main__':
    unittest.main()
