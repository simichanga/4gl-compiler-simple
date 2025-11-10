# src/parser/ast_nodes.py
from dataclasses import dataclass
from typing import List, Optional, Any

@dataclass
class ASTNode:
    line: int
    column: int

@dataclass
class Program(ASTNode):
    definitions: List['Definition']
    main: Optional['MainBlock']

@dataclass
class Definition(ASTNode):
    pass

@dataclass
class VariableDecl(Definition):
    name: str
    type_name: str
    size: Optional[int] = None

@dataclass
class FunctionDef(Definition):
    name: str
    params: List[VariableDecl]
    locals: List[VariableDecl]
    body: List['Statement']
    return_type: Optional[str] = None

@dataclass
class MainBlock(ASTNode):
    locals: List[VariableDecl]
    body: List['Statement']

@dataclass
class Statement(ASTNode):
    pass

@dataclass
class LetStatement(Statement):
    variable: str
    expression: 'Expression'

@dataclass
class DisplayStatement(Statement):
    expressions: List['Expression']

@dataclass
class IfStatement(Statement):
    condition: 'Expression'
    then_body: List[Statement]
    else_body: Optional[List[Statement]]

@dataclass
class WhileStatement(Statement):
    condition: 'Expression'
    body: List[Statement]

@dataclass
class ForStatement(Statement):
    variable: str
    start: 'Expression'
    end: 'Expression'
    body: List[Statement]

@dataclass
class ReturnStatement(Statement):
    expression: Optional['Expression']

@dataclass
class CallStatement(Statement):
    function: str
    arguments: List['Expression']

@dataclass
class Expression(ASTNode):
    pass

@dataclass
class BinaryOp(Expression):
    left: Expression
    operator: str
    right: Expression

@dataclass
class UnaryOp(Expression):
    operator: str
    operand: Expression

@dataclass
class Literal(Expression):
    value: Any
    type_name: str

@dataclass
class Variable(Expression):
    name: str

@dataclass
class FunctionCall(Expression):
    name: str
    arguments: List[Expression]
