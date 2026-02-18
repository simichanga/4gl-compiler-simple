# src/parser/ast_nodes.py
from dataclasses import dataclass, field
from typing import List, Optional, Any

@dataclass
class ASTNode:
    line: int = 0
    column: int = 0
    node_type: str = field(init=False)

    def __post_init__(self):
        self.node_type = self.__class__.__name__

@dataclass
class Program(ASTNode):
    definitions: List['Definition'] = field(default_factory=list)
    main: Optional['MainBlock'] = None

@dataclass
class Definition(ASTNode):
    pass

@dataclass
class VariableDecl(Definition):
    name: str = ""
    type_name: str = ""
    size: Optional[int] = None
    # Added for record support
    fields: List['RecordFieldDecl'] = field(default_factory=list)  # Used for record fields
    is_record: bool = False  # Flag indicating if this is a record type

@dataclass
class RecordFieldDecl(ASTNode):  # New AST node for record fields
    name: str = ""
    type_name: str = ""
    size: Optional[int] = None

@dataclass
class FunctionDef(Definition):
    name: str = ""
    params: List[VariableDecl] = field(default_factory=list)
    locals: List[VariableDecl] = field(default_factory=list)
    body: List['Statement'] = field(default_factory=list)
    return_type: Optional[str] = None

@dataclass
class MainBlock(ASTNode):
    locals: List[VariableDecl] = field(default_factory=list)
    body: List['Statement'] = field(default_factory=list)

@dataclass
class Statement(ASTNode):
    pass

@dataclass
class LetStatement(Statement):
    variable: str = ""
    expression: 'Expression' = None

@dataclass
class DisplayStatement(Statement):
    expressions: List['Expression'] = field(default_factory=list)

@dataclass
class IfStatement(Statement):
    condition: 'Expression' = None
    then_body: List[Statement] = field(default_factory=list)
    else_body: Optional[List[Statement]] = None

@dataclass
class WhileStatement(Statement):
    condition: 'Expression' = None
    body: List[Statement] = field(default_factory=list)

@dataclass
class ForStatement(Statement):
    variable: str = ""
    start: 'Expression' = None
    end: 'Expression' = None
    body: List[Statement] = field(default_factory=list)

@dataclass
class ReturnStatement(Statement):
    expression: Optional['Expression'] = None

@dataclass
class CallStatement(Statement):
    function: str = ""
    arguments: List['Expression'] = field(default_factory=list)

@dataclass
class Expression(ASTNode):
    pass

@dataclass
class BinaryOp(Expression):
    left: Expression = None
    operator: str = ""
    right: Expression = None

@dataclass
class UnaryOp(Expression):
    operator: str = ""
    operand: Expression = None

@dataclass
class Literal(Expression):
    value: Any = None
    type_name: str = ""

@dataclass
class Variable(Expression):
    name: str = ""

@dataclass
class FunctionCall(Expression):
    name: str = ""
    arguments: List[Expression] = field(default_factory=list)