import unittest

import numpy as np
from scipy import sparse

from benchmark_general import board_axes, evaluate
from general_scores import associations, collect
from scoring_benchmark import association


class GeneralScores(unittest.TestCase):
    def test_binary_units(self):
        words = [["ice","cream","cream"],["ice"],["pie"]]
        row = dict(words=words, pos=[["NOUN"]*len(s) for s in words],
                   surfaces=words, paragraphs=[0,0,1])
        ids = {"ice":0,"cream":1,"ice_cream":2,"pie":3}
        s,p = collect([row,row], ids, {"ice cream":"ice cream"})
        np.testing.assert_array_equal(s.toarray(), [[1,1,1,0],[1,0,0,0],[0,0,0,1]]*2)
        np.testing.assert_array_equal(p.toarray(), [[1,1,1,0],[0,0,0,1]]*2)

    def test_merged_only_units(self):
        words = [["hot","dog"],["dog"],["hot","dog","dog"],["unknown"]]
        row = dict(words=words, pos=[["NOUN"]*len(s) for s in words],
                   surfaces=words, paragraphs=[0,1,2,3])
        ids = {"hot":0,"dog":1,"hot_dog":2}
        s,p = collect([row],ids,{"hot dog":"hot dog"},include_components=False)
        for matrix in (s,p):
            np.testing.assert_array_equal(matrix.toarray(),[[0,0,1],[0,1,0],[0,1,1],[0,0,0]])

    def test_query_scoring_matches_full_matrix(self):
        from test_phrase_policy import anchor_matrix
        x = sparse.csr_matrix([[1,1,0],[1,1,1],[0,0,1],[0,0,0]],dtype=np.float32)
        scores,joint = anchor_matrix(x,[2,0])
        np.testing.assert_allclose(scores,associations(x).toarray()[[2,0]])
        np.testing.assert_array_equal(joint,[[1,1,2],[2,2,1]])

    def test_block_association(self):
        x = np.array([[1,1,0],[1,1,1],[0,0,1],[0,0,0]],float)
        result = associations(sparse.csr_matrix(x),batch=1).toarray()
        ref = association(x.T@x, np.outer(x.sum(0),x.sum(0))/len(x))
        np.fill_diagonal(ref,0)
        np.testing.assert_allclose(result,ref,atol=1e-7)

    def test_rank_and_margin(self):
        rows = [dict(split="dev",task="association",word="a",A="b",B="",expected="1"),
                dict(split="dev",task="direction",word="a",A="b",B="c",expected="B")]
        indices = dict(a=0,b=1,c=2)
        _, details = evaluate(rows,np.array([[2,1,1],[1,2,0],[2,0,2]]),indices,indices)
        self.assertEqual(details[0]["rank"],2)
        self.assertEqual(details[1]["passed"],1)

    def test_half(self):
        row = dict(mode="half",x_minus="a",x_plus="b",y_minus="c",y_plus="d",
                   z_minus="e",z_plus="f")
        self.assertEqual(board_axes(row)[2],(None,"f"))
